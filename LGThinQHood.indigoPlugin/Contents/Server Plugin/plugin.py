#! /usr/bin/env python3
# -*- coding: utf-8 -*-

"""
LG ThinQ Hood Indigo plugin.

Provides one Indigo custom device for an LG ThinQ range hood and plugin actions
for the hood fan, hood light, and status refresh. The plugin uses LG's ThinQ
Connect API through the thinqconnect Python SDK.
"""

import asyncio
import json
import logging
import uuid

import indigo

try:
    from aiohttp import ClientSession
    from thinqconnect.thinq_api import ThinQApi
except Exception as import_error:
    ClientSession = None
    ThinQApi = None
    IMPORT_ERROR = import_error
else:
    IMPORT_ERROR = None


class Plugin(indigo.PluginBase):
    def __init__(self, plugin_id, plugin_display_name, plugin_version, plugin_prefs):
        super().__init__(plugin_id, plugin_display_name, plugin_version, plugin_prefs)
        self.debug = bool(plugin_prefs.get("debugLogging", False))
        self.logger.setLevel(logging.DEBUG if self.debug else logging.INFO)

    # ---------------------------------------------------------------------
    # Indigo lifecycle and configuration
    # ---------------------------------------------------------------------

    def startup(self):
        self.debug = bool(self.pluginPrefs.get("debugLogging", False))
        self.logger.setLevel(logging.DEBUG if self.debug else logging.INFO)

        if IMPORT_ERROR is not None:
            self.logger.error(
                "Missing Python dependency. Install with: python3 -m pip install thinqconnect aiohttp. "
                "Import error: %s", IMPORT_ERROR
            )
            return

        if not self.pluginPrefs.get("clientId"):
            self.pluginPrefs["clientId"] = str(uuid.uuid4())
            self.logger.info("Generated LG ThinQ client ID and stored it in plugin preferences.")

        self.logger.info("LG ThinQ Hood plugin started.")

        if self.pluginPrefs.get("accessToken"):
            try:
                devices = self._refresh_device_cache(include_profiles=True)
                self.logger.info("LG ThinQ hood device cache refreshed at startup (%d ThinQ device(s)).", len(devices))
            except Exception as exc:
                self.logger.warning("Could not refresh LG ThinQ device cache at startup: %s", exc)

    def validatePrefsConfigUi(self, values_dict):
        errors_dict = indigo.Dict()

        if not values_dict.get("accessToken"):
            errors_dict["accessToken"] = "An LG ThinQ Personal Access Token is required."

        country = values_dict.get("countryCode", "").strip().upper()
        if len(country) != 2:
            errors_dict["countryCode"] = "Use a two-letter country code, for example CA or US."
        values_dict["countryCode"] = country

        if not values_dict.get("clientId"):
            values_dict["clientId"] = str(uuid.uuid4())

        if len(errors_dict) == 0:
            try:
                devices = self._run_async(
                    self._async_get_device_list_enriched(prefs=values_dict, include_profiles=True)
                )
                self._store_device_cache(devices)
                self.logger.info("LG ThinQ token accepted; cached %d ThinQ device(s) for setup.", len(devices))
            except Exception as exc:
                errors_dict["accessToken"] = (
                    "Could not fetch LG ThinQ devices. Check the token, country code, scopes, and internet access."
                )
                self.logger.error("Unable to fetch LG ThinQ devices while saving plugin config: %s", exc)

        if len(errors_dict) > 0:
            return False, values_dict, errors_dict
        return True, values_dict

    def validateDeviceConfigUi(self, values_dict, type_id, dev_id):
        errors_dict = indigo.Dict()

        if not values_dict.get("deviceId"):
            errors_dict["deviceId"] = "Select the LG ThinQ hood device."

        for key in (
            "fanOffValue", "fanStep1Value", "fanStep2Value", "fanStep3Value", "fanStep4Value", "fanStep5Value",
            "lightOffValue", "lightLowValue", "lightHighValue",
        ):
            if not self._is_int(values_dict.get(key)):
                errors_dict[key] = "Must be an integer raw value from the LG hood profile."

        if len(errors_dict) > 0:
            return False, values_dict, errors_dict
        return True, values_dict

    def deviceStartComm(self, dev):
        try:
            self.refresh_device(dev)
        except Exception as exc:
            self._set_error(dev, exc)
            self.logger.warning("Could not refresh %s at startup: %s", dev.name, exc)

    # ---------------------------------------------------------------------
    # User actions
    # ---------------------------------------------------------------------

    def actionSetFanSpeed(self, action, dev):
        speed_name = action.props.get("fanSpeed", "off")
        fan_raw = self._fan_value(dev, speed_name)
        self.logger.info("Setting %s fan speed to %s", dev.name, speed_name)
        self._set_fan_raw(dev, fan_raw, speed_name)

    def actionSetLightLevel(self, action, dev):
        level_name = action.props.get("lightLevel", "off")
        light_raw = self._light_value(dev, level_name)
        self.logger.info("Setting %s light level to %s", dev.name, level_name)
        self._set_light_raw(dev, light_raw, level_name)

    def actionRefreshStatus(self, action, dev):
        self.refresh_device(dev)

    # ---------------------------------------------------------------------
    # Plugin menu callbacks and dynamic menus
    # ---------------------------------------------------------------------

    def menuListDevices(self):
        try:
            devices = self._refresh_device_cache(include_profiles=True)
            self._log_device_summary(devices, reason="menu")
        except Exception as exc:
            self.logger.error("Unable to list LG ThinQ devices: %s", exc)

    def refreshDeviceListButton(self, values_dict=None, type_id=None, dev_id=None):
        try:
            devices = self._refresh_device_cache(include_profiles=True)
            self.logger.info("LG ThinQ device list refreshed (%d ThinQ device(s)).", len(devices))
        except Exception as exc:
            self.logger.error("Unable to refresh LG ThinQ device list: %s", exc)
        return values_dict

    def listThinQHoodDevices(self, filter="", valuesDict=None, typeId="", targetId=0):
        try:
            devices = self._run_async(self._async_get_device_list_enriched(include_profiles=True))
            self._store_device_cache(devices)
        except Exception as exc:
            self.logger.warning("Using cached LG ThinQ hood list; live refresh failed: %s", exc)
            devices = self._load_device_cache()

        options = []
        for item in devices:
            device_id = self._get_device_id(item)
            if device_id and self._device_is_hood(item):
                options.append((device_id, self._device_label(item)))

        if not options:
            return [("", "No ThinQ hoods found - check token scopes and that the hood is in the LG ThinQ app")]
        return options

    # ---------------------------------------------------------------------
    # LG ThinQ API calls
    # ---------------------------------------------------------------------

    async def _async_api(self, prefs=None):
        if IMPORT_ERROR is not None:
            raise RuntimeError("Missing thinqconnect/aiohttp dependencies")

        prefs = prefs or self.pluginPrefs
        access_token = str(prefs.get("accessToken", "")).strip()
        country_code = str(prefs.get("countryCode", "CA")).strip().upper()
        client_id = str(prefs.get("clientId", "")).strip() or str(uuid.uuid4())

        session = ClientSession()
        api = ThinQApi(
            session=session,
            access_token=access_token,
            country_code=country_code,
            client_id=client_id,
        )
        return session, api

    async def _async_get_device_list_enriched(self, prefs=None, include_profiles=False):
        session, api = await self._async_api(prefs=prefs)
        try:
            raw = await api.async_get_device_list()
            devices = self._normalize_device_list(raw)
            enriched = []
            for item in devices:
                entry = {"device": item}
                device_id = self._get_device_id(item)
                if device_id:
                    entry["deviceId"] = device_id
                    if include_profiles:
                        try:
                            entry["profile"] = await api.async_get_device_profile(device_id=device_id)
                        except Exception as exc:
                            entry["profileError"] = str(exc)
                enriched.append(entry)
            return enriched
        finally:
            await session.close()

    async def _async_get_status(self, device_id):
        session, api = await self._async_api()
        try:
            return await api.async_get_device_status(device_id=device_id)
        finally:
            await session.close()

    async def _async_control(self, device_id, payload):
        session, api = await self._async_api()
        try:
            return await api.async_post_device_control(device_id=device_id, payload=payload)
        finally:
            await session.close()

    @staticmethod
    def _run_async(coro):
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            finally:
                asyncio.set_event_loop(None)
                loop.close()

    # ---------------------------------------------------------------------
    # Hood command and status handling
    # ---------------------------------------------------------------------

    def refresh_device(self, dev):
        status = self._run_async(self._async_get_status(dev.pluginProps["deviceId"]))
        self._update_states_from_status(dev, status)
        self._clear_error(dev)

    def _set_fan_raw(self, dev, fan_raw, fan_label=None):
        current_light = self._current_light_raw(dev)
        payload = self._hood_payload(fan_raw, current_light)
        result = self._run_async(self._async_control(dev.pluginProps["deviceId"], payload))
        self.logger.debug("LG ThinQ hood control result: %s", result)
        self._update_states(dev, fan_raw=fan_raw, fan_label=fan_label)
        self._clear_error(dev)

    def _set_light_raw(self, dev, light_raw, light_label=None):
        current_fan = self._current_fan_raw(dev)
        payload = self._hood_payload(current_fan, light_raw)
        result = self._run_async(self._async_control(dev.pluginProps["deviceId"], payload))
        self.logger.debug("LG ThinQ hood control result: %s", result)
        self._update_states(dev, light_raw=light_raw, light_label=light_label)
        self._clear_error(dev)

    @staticmethod
    def _hood_payload(fan_raw, light_raw):
        return {
            "ventilation": {"fanSpeed": int(fan_raw)},
            "lamp": {"lampBrightness": int(light_raw)},
        }

    def _update_states_from_status(self, dev, status):
        fan_raw = self._extract_nested_int(status, "ventilation", "fanSpeed")
        light_raw = self._extract_nested_int(status, "lamp", "lampBrightness")
        self._update_states(dev, fan_raw=fan_raw, light_raw=light_raw)

    def _update_states(self, dev, fan_raw=None, light_raw=None, fan_label=None, light_label=None):
        updates = []

        def add_state(key, value):
            if key in dev.states:
                updates.append({"key": key, "value": value})

        if fan_raw is not None:
            fan_label = fan_label or self._fan_label_from_raw(dev, fan_raw)
            add_state("fanRaw", int(fan_raw))
            add_state("fanSpeed", fan_label)

        if light_raw is not None:
            light_label = light_label or self._light_label_from_raw(dev, light_raw)
            add_state("lightRaw", int(light_raw))
            add_state("lightLevel", light_label)

        if updates:
            dev.updateStatesOnServer(updates)

    def _current_fan_raw(self, dev):
        try:
            status = self._run_async(self._async_get_status(dev.pluginProps["deviceId"]))
            value = self._extract_nested_int(status, "ventilation", "fanSpeed")
            if value is not None:
                return int(value)
        except Exception as exc:
            self.logger.debug("Could not read current fan status for payload preservation: %s", exc)

        value = dev.states.get("fanRaw", None)
        return int(value) if value is not None else self._fan_value(dev, "off")

    def _current_light_raw(self, dev):
        try:
            status = self._run_async(self._async_get_status(dev.pluginProps["deviceId"]))
            value = self._extract_nested_int(status, "lamp", "lampBrightness")
            if value is not None:
                return int(value)
        except Exception as exc:
            self.logger.debug("Could not read current light status for payload preservation: %s", exc)

        value = dev.states.get("lightRaw", None)
        return int(value) if value is not None else self._light_value(dev, "off")

    def _fan_value(self, dev, speed_name):
        key_map = {
            "off": "fanOffValue",
            "step1": "fanStep1Value",
            "step2": "fanStep2Value",
            "step3": "fanStep3Value",
            "step4": "fanStep4Value",
            "step5": "fanStep5Value",
        }
        return int(dev.pluginProps.get(key_map.get(speed_name, "fanOffValue"), "0"))

    def _light_value(self, dev, level_name):
        key_map = {
            "off": "lightOffValue",
            "low": "lightLowValue",
            "high": "lightHighValue",
        }
        return int(dev.pluginProps.get(key_map.get(level_name, "lightOffValue"), "0"))

    def _fan_label_from_raw(self, dev, raw):
        mapping = {
            self._fan_value(dev, "off"): "off",
            self._fan_value(dev, "step1"): "step1",
            self._fan_value(dev, "step2"): "step2",
            self._fan_value(dev, "step3"): "step3",
            self._fan_value(dev, "step4"): "step4",
            self._fan_value(dev, "step5"): "step5",
        }
        return mapping.get(int(raw), "raw:%s" % raw)

    def _light_label_from_raw(self, dev, raw):
        mapping = {
            self._light_value(dev, "off"): "off",
            self._light_value(dev, "low"): "low",
            self._light_value(dev, "high"): "high",
        }
        return mapping.get(int(raw), "raw:%s" % raw)

    # ---------------------------------------------------------------------
    # Device-list helpers
    # ---------------------------------------------------------------------

    def _refresh_device_cache(self, include_profiles=False):
        devices = self._run_async(self._async_get_device_list_enriched(include_profiles=include_profiles))
        self._store_device_cache(devices)
        return devices

    def _store_device_cache(self, devices):
        try:
            self.pluginPrefs["deviceCacheJson"] = json.dumps(devices, default=str, ensure_ascii=False)
        except Exception as exc:
            self.logger.debug("Could not store LG ThinQ device cache: %s", exc)

    def _load_device_cache(self):
        try:
            cached = self.pluginPrefs.get("deviceCacheJson", "[]")
            value = json.loads(cached)
            return value if isinstance(value, list) else []
        except Exception:
            return []

    def _log_device_summary(self, devices, reason="manual"):
        if not devices:
            self.logger.info("No LG ThinQ devices returned.")
            return
        self.logger.info("LG ThinQ devices found (%s):", reason)
        for item in devices:
            self.logger.info("LG ThinQ device: %s", self._device_label(item))
        self.logger.debug("Raw enriched LG ThinQ device list: %s", self._safe_json(devices))

    def _device_is_hood(self, item):
        text = self._safe_json(item).lower()
        return "device_hood" in text or "studio_hood" in text or "hood" in text

    def _device_label(self, item):
        device_id = self._get_device_id(item) or "unknown-id"
        name = self._find_first_recursive(item, [
            "alias", "deviceAlias", "deviceName", "name", "nickName", "nickname", "userDefinedName",
        ]) or "unnamed"
        device_type = self._find_first_recursive(item, [
            "deviceType", "deviceTypeCode", "type", "productType", "productCode", "modelType",
        ]) or "unknown type"
        model = self._find_first_recursive(item, [
            "modelName", "modelId", "model", "modelNumber", "productModelName", "productModelCode",
        ]) or "unknown model"
        short_id = device_id[:8] + "..." if len(device_id) > 12 else device_id
        return "%s | %s | %s | %s" % (name, device_type, model, short_id)

    @staticmethod
    def _get_device_id(item):
        return Plugin._find_first_recursive(item, ["deviceId", "device_id", "id", "device_id_str"])

    @staticmethod
    def _find_first_recursive(value, keys):
        keys_lower = {k.lower(): k for k in keys}
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key).lower() in keys_lower and item not in (None, ""):
                    return str(item)
            for item in value.values():
                found = Plugin._find_first_recursive(item, keys)
                if found not in (None, ""):
                    return found
        elif isinstance(value, list):
            for item in value:
                found = Plugin._find_first_recursive(item, keys)
                if found not in (None, ""):
                    return found
        return None

    @staticmethod
    def _normalize_device_list(raw):
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict):
            for key in ("devices", "deviceList", "items", "item", "data", "result", "response"):
                value = raw.get(key)
                if isinstance(value, list):
                    return value
                if isinstance(value, dict):
                    nested = Plugin._normalize_device_list(value)
                    if nested:
                        return nested
        return []

    @staticmethod
    def _safe_json(value):
        try:
            return json.dumps(value, default=str, ensure_ascii=False)
        except Exception:
            return str(value)

    # ---------------------------------------------------------------------
    # Small utilities
    # ---------------------------------------------------------------------

    @staticmethod
    def _extract_nested_int(data, resource, key):
        try:
            value = data.get(resource, {}).get(key)
            if value is None:
                return None
            return int(value)
        except Exception:
            return None

    @staticmethod
    def _is_int(value):
        try:
            int(str(value))
            return True
        except Exception:
            return False

    def _set_error(self, dev, exc):
        if "lastError" in dev.states:
            dev.updateStateOnServer("lastError", str(exc))

    def _clear_error(self, dev):
        if "lastError" in dev.states:
            dev.updateStateOnServer("lastError", "")
