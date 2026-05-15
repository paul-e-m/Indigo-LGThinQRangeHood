# LG ThinQ Hood Indigo Plugin

An Indigo plugin for controlling an LG ThinQ-connected range hood from Indigo.

## Features

- Creates a single Indigo device type: **LG ThinQ Range Hood**
- Controls the hood fan with six discrete states:
  - Off
  - Step 1
  - Step 2
  - Step 3
  - Step 4
  - Step 5
- Controls the hood light with three discrete states:
  - Off
  - Low
  - High
- Refreshes hood status from LG ThinQ
- Stores the current fan and light state in Indigo device states
- Uses LG's ThinQ Connect API through the `thinqconnect` Python package

## Requirements

- Indigo 2025.x or another Indigo version compatible with plugin API v3.x
- A Wi-Fi-connected LG ThinQ range hood registered in the LG ThinQ mobile app
- An LG ThinQ Personal Access Token with these permissions:
  - View all devices
  - View all device statuses
  - Control devices
- Python packages installed on the Indigo server Mac:

```bash
python3 -m pip install thinqconnect aiohttp
```

## Getting an LG ThinQ Personal Access Token

The plugin uses LG's ThinQ Connect API. To use that API, you need a Personal Access Token from LG.

1. Make sure the range hood is already added to your LG account and works in the **LG ThinQ** mobile app.
2. Open LG's ThinQ Connect Personal Access Token page:

   <https://connect-pat.lgthinq.com/>

3. Sign in with the same LG account used by the LG ThinQ mobile app.
4. Create a new token.
5. Give the token a clear name, such as `Indigo LG ThinQ Hood`.
6. Select these permissions:
   - Permission to view all devices
   - Permission to view all device statuses
   - Permission to control devices
7. Create the token.
8. Copy the token immediately and save it somewhere secure.

Treat the token like a password. Anyone with the token may be able to view or control the ThinQ devices allowed by the token permissions.

## Installation

1. Download the latest `LGThinQHood.indigoPlugin.zip` release.
2. Unzip the file.
3. Double-click `LGThinQHood.indigoPlugin` on the Indigo server Mac.
4. Let Indigo install and enable the plugin.
5. In Indigo, open **Plugins > LG ThinQ Hood > Configure Plugin...**.
6. Enter:
   - **LG ThinQ Personal Access Token**
   - **Country Code**, such as `CA` or `US`
7. Save the plugin configuration.

When the plugin configuration is saved, the plugin contacts LG ThinQ and caches the available ThinQ devices so the range hood can be selected from a dropdown menu.

## Creating the range hood device

Create the range hood using Indigo's standard device workflow:

1. In Indigo, create a new device.
2. Choose the **LG ThinQ Hood** plugin.
3. Select the **LG ThinQ Range Hood** model.
4. Open the device settings.
5. Select the LG ThinQ hood from the **LG ThinQ Hood** dropdown.
6. Save the device.

The device dropdown is populated from the LG ThinQ account configured in the plugin settings.

## Actions

The plugin adds these Indigo actions.

### Set Hood Fan

Sets the hood fan to one of the supported discrete fan states:

- Set to Off
- Set to Step 1
- Set to Step 2
- Set to Step 3
- Set to Step 4
- Set to Step 5

### Set Hood Light

Sets the hood light to one of the supported discrete light states:

- Set to Off
- Set to Low
- Set to High

### Refresh Hood Status

Fetches the current hood status from LG ThinQ and updates the Indigo device states.

## Device states

The **LG ThinQ Range Hood** Indigo device exposes these states:

| State | Description |
| --- | --- |
| `fanSpeed` | Human-readable fan state: `off`, `step1`, `step2`, `step3`, `step4`, `step5`, or `raw:<value>` |
| `fanRaw` | Raw numeric fan value reported by LG ThinQ |
| `lightLevel` | Human-readable light state: `off`, `low`, `high`, or `raw:<value>` |
| `lightRaw` | Raw numeric light value reported by LG ThinQ |
| `lastError` | Last error message recorded by the plugin, cleared after successful commands/status refreshes |

## How it works

LG hood control requires sending both fan and light values in the same control payload:

```json
{
  "ventilation": {
    "fanSpeed": 1
  },
  "lamp": {
    "lampBrightness": 2
  }
}
```

To preserve the other control when changing one setting:

- When setting the fan, the plugin reads the current light value from ThinQ and includes it in the command payload.
- When setting the light, the plugin reads the current fan value from ThinQ and includes it in the command payload.

The default raw mappings are:

| Control | Indigo value | LG raw value |
| --- | --- | ---: |
| Fan | Off | 0 |
| Fan | Step 1 | 1 |
| Fan | Step 2 | 2 |
| Fan | Step 3 | 3 |
| Fan | Step 4 | 4 |
| Fan | Step 5 | 5 |
| Light | Off | 0 |
| Light | Low | 1 |
| Light | High | 2 |

The raw values are stored as hidden device properties. They can be changed in the plugin code if a future hood model uses different mappings.

## Troubleshooting

### No hoods appear in the device dropdown

Check that:

- The hood is visible and controllable in the LG ThinQ mobile app.
- The Personal Access Token belongs to the same LG account used by the mobile app.
- The token includes device view, status view, and control permissions.
- The country code is correct, such as `CA` or `US`.
- The Indigo server Mac has internet access.

You can also run **Plugins > LG ThinQ Hood > List LG ThinQ Devices in Event Log** to see what the API returns.

### Missing dependency error at startup

Install the required Python packages on the Indigo server Mac:

```bash
python3 -m pip install thinqconnect aiohttp
```

Then restart the plugin.

### Fan or light command changes the wrong control

This plugin sends both fan and light values because the LG hood endpoint expects both values in the same command payload. The plugin reads the current value of the other control before sending a command. If the hood was changed outside Indigo and the command appears to preserve a stale value, run **Refresh Hood Status** and try again.

### Status shows `raw:<value>`

The hood reported a raw value that is not in the plugin's known mapping. Enable debug logging and check the Indigo Event Log, then update the raw mapping in the plugin if needed.

## Repository layout

```text
LGThinQHood.indigoPlugin/
  Contents/
    Info.plist
    requirements.txt
    Resources/
      README.md
    Server Plugin/
      plugin.py
      PluginConfig.xml
      Devices.xml
      Actions.xml
      MenuItems.xml
```

## Security notes

The LG ThinQ Personal Access Token is stored in Indigo plugin preferences. Treat it like a password. Anyone with the token may be able to view or control ThinQ devices allowed by the token permissions.

The plugin caches non-secret device metadata and selected ThinQ device IDs so Indigo can populate dropdown menus and address the selected hood.

## License

This project is licensed under the GNU General Public License version 3. See the repository `LICENSE` file for details.
