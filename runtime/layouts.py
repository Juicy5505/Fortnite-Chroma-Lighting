"""Read installed SDK maps without initializing or taking control of lighting."""
from __future__ import annotations

import json
import os
from pathlib import Path

from sdk import DEVICES

# Physical topology references only: these are not Windows SDK frame dimensions.
REFERENCES = {
    (0x1532, 0x0F1D): {'rows': 1, 'columns': 8, 'source': 'openrazer accessory.py RazerMouseBungeeV3Chroma'},
    (0x1532, 0x006C): {'rows': 1, 'columns': 20, 'source': 'openrazer mouse.py RazerMambaElite'},
}


def device_layouts(directory=None, controller=None):
    directory = Path(directory) if directory is not None else Path(
        os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Razer Chroma SDK' / 'Devices'
    state = controller or {}
    fresh = state.get('fresh') is True
    diagnostics = state.get('sdk_diagnostics', {}) if fresh else {}
    connections = diagnostics.get('connections', {})
    results = state.get('sdk_last_result', {}) if fresh else {}
    devices, seen, skipped = [], set(), 0
    for path in sorted(directory.glob('*.json')):
        try:
            param = json.loads(path.read_text(encoding='utf-8-sig'))['param']
            config = param['ledConfig']
            rows, columns = config['MatrixMaxRow'], config['MatrixMaxCol']
            if (type(rows) is not int or type(columns) is not int
                    or not 1 <= rows <= 30 or not 1 <= columns <= 30):
                raise ValueError('Unsupported matrix dimensions')
            mapping = []
            physical = set()
            for cell in config.get('LedMatrix', []):
                position, led = cell['MatrixPos'], cell['DevicePos']
                if (len(position) != 2 or len(led) != 2
                        or any(type(v) is not int or v < 0 for v in position + led)
                        or position[0] >= rows or position[1] >= columns
                        or tuple(led) in physical):
                    raise ValueError('Invalid LED mapping')
                physical.add(tuple(led))
                mapping.append({'device_position': led, 'matrix_position': position})
            vid, pid = int(config['VID']), int(config['PID'])
            category = str(param['category'])
            family = {'mousemat': 'mousepad', 'accessory': 'bungee'}.get(category, category)
            name = str(param['productName'])
            # Duplicate registrations describe the same model, not extra hardware.
            key = (vid, pid, name, rows, columns, json.dumps(mapping, sort_keys=True))
            if key in seen:
                continue
            seen.add(key)
            container = str(param.get('containerId', '')).strip('{}').lower()
            target = 'bungee:' + container if family == 'bungee' and 'bungee' in name.lower() else family
            query = connections.get(target, {})
            connected = query.get('connected') if isinstance(query, dict) else None
            devices.append({
                'name': name, 'vendor_id': f'{vid:04X}', 'product_id': f'{pid:04X}',
                'category': category, 'windows_matrix': {'rows': rows, 'columns': columns},
                'mapped_led_count': len(physical), 'led_map': mapping,
                'physical_reference': REFERENCES.get((vid, pid)),
                'render_frame': ({'rows': DEVICES[family][2], 'columns': DEVICES[family][3]}
                                 if family in DEVICES else {'rows': rows, 'columns': columns}),
                'connection_scope': 'device query' if family == 'bungee' else 'SDK family, not individual device',
                'connected': connected if isinstance(connected, bool) else None,
                'last_sdk_result': results.get(target), 'physical_verified': False,
            })
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            skipped += 1
    return {'metadata_available': directory.is_dir(), 'controller_fresh': fresh,
            'devices': devices, 'skipped_records': skipped,
            'notes': ['Installed metadata is not device presence.',
                      'Physical reference, installed matrix and render frame use different coordinate spaces.',
                      'Zero SDK results do not prove visible LEDs.'], 'physical_verified': False}
