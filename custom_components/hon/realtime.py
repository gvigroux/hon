"""Real-time updates: the hOn cloud pushes every state change over MQTT, the same channel the hOn app uses.

Only listens. The 60 s poll stays in charge, so losing this channel only makes updates slower.
"""
import asyncio
import json
import logging
import secrets
import ssl
from urllib.parse import quote

from .const import API_URL

_LOGGER = logging.getLogger(__name__)

MQTT_HOST = "a30f6tqw0oh1x0-ats.iot.eu-west-1.amazonaws.com"
MQTT_PORT = 443
MQTT_AUTHORIZER = "candy-iot-authorizer"
KEEPALIVE = 60
CONNECT_TIMEOUT = 30
RETRY_MIN = 30
RETRY_MAX = 600

STATUS_TOPIC = "appliancestatus"
PRESENCE_TOPIC = "/presence/"


def parse_parameters(payload):
    """Return {name: value} from a status message, or {} when it can't be read."""
    try:
        return {
            item["parName"]: item["parNewVal"]
            for item in json.loads(payload).get("parameters", [])
            if item.get("parNewVal") is not None
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


class HonRealtime:
    """Keeps one MQTT connection open and hands each message to the right coordinator."""

    def __init__(self, hass, hon):
        self._hass = hass
        self._hon = hon
        self._connected = False

    async def run(self):
        """Stay connected until cancelled, with a fresh session for every attempt."""
        delay = RETRY_MIN
        while True:
            self._connected = False
            try:
                await self._connect_once()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # the poll covers for it, so never fail the setup
                _LOGGER.debug("hOn real-time channel failed: %s", type(err).__name__)
            if self._connected:
                delay = RETRY_MIN
            _LOGGER.debug("hOn real-time channel closed, next attempt in %s s", delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, RETRY_MAX)

    def topics(self):
        """Map every topic worth listening to to the appliance it belongs to."""
        return {
            topic: appliance["macAddress"]
            for appliance in self._hon.appliances
            for topic in (appliance.get("topics") or {}).get("subscribe", [])
            if STATUS_TOPIC in topic or PRESENCE_TOPIC in topic
        }

    async def _connect_once(self):
        topics = self.topics()
        if not topics:
            return
        signature = await self._hon.async_get_mqtt_signature()
        if not signature:
            return

        loop = self._hass.loop
        closed = asyncio.Event()
        accepted = loop.create_future()

        def answer(result):
            if not accepted.done():
                accepted.set_result(result)
            if not result:
                closed.set()

        # paho calls these from its own thread
        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                loop.call_soon_threadsafe(answer, False)
                return
            for topic in topics:
                client.subscribe(topic)
            loop.call_soon_threadsafe(answer, True)

        def on_disconnect(client, userdata, flags, reason_code, properties):
            loop.call_soon_threadsafe(answer, False)

        def on_message(client, userdata, message):
            loop.call_soon_threadsafe(self.handle_message, message.topic, topics.get(message.topic), message.payload)

        client = await self._hass.async_add_executor_job(self._create_client, signature)
        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        try:
            await self._hass.async_add_executor_job(client.connect, MQTT_HOST, MQTT_PORT, KEEPALIVE)
            client.loop_start()
            async with asyncio.timeout(CONNECT_TIMEOUT):
                self._connected = await accepted
            if self._connected:
                _LOGGER.debug("hOn real-time channel connected, %s topics", len(topics))
                await closed.wait()
        finally:
            await self._hass.async_add_executor_job(self._stop_client, client)

    def _create_client(self, signature):
        # Imported here because it is slow and this runs outside the event loop
        import paho.mqtt.client as mqtt

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{self._hon.mobile_id}_{secrets.token_hex(8)}",
            transport="websockets",
            protocol=mqtt.MQTTv5,
            reconnect_on_failure=False,  # the credentials expire, so run() reconnects with new ones
        )
        client.username_pw_set(
            f"?x-amz-customauthorizer-name={MQTT_AUTHORIZER}"
            f"&x-amz-customauthorizer-signature={quote(signature, safe='')}"
            f"&token={self._hon.id_token}"
        )
        client.ws_set_options(path="/mqtt")
        client.tls_set_context(ssl.create_default_context())
        return client

    @staticmethod
    def _stop_client(client):
        client.disconnect()
        client.loop_stop()

    def handle_message(self, topic, mac, payload):
        """Apply one message. Runs in the event loop."""
        coordinator = self._hon.get_coordinator(mac)
        if coordinator is None or coordinator.device is None:
            return
        if PRESENCE_TOPIC in topic:
            self._refresh(coordinator)
            return
        parameters = parse_parameters(payload)
        if not parameters:
            return
        if coordinator.device.apply_push(parameters):
            # The program name and the options of a cycle are only in the context
            self._refresh(coordinator)
            return
        try:
            # Not async_set_updated_data: it would postpone the next poll with every message
            coordinator.async_update_listeners()
        except Exception:
            _LOGGER.exception("hOn real-time update could not be shown")

    def _refresh(self, coordinator):
        self._hass.async_create_task(coordinator.async_request_refresh())
