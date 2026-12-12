
## Controller  (Main.dc.html, 1440x1780)
- h1: ['Controller']
- cards (h2): ['Drive', 'Voice and music', 'Record and playback', 'Actions', 'Emergency stop', 'Feel tuning', 'Motion models']
- sections: ['Health', 'Duck state', 'Drive', 'Voice and music', 'Record and playback', 'Actions', 'Emergency stop check', 'Feel tuning', 'Motion models']
- buttons: ['3D pose', "Auto · robotd doesn't support it yet", 'Camera {{ camWord }}', 'Edit key map', 'Go limp Space', 'Light {{ lightWord }}', 'Listen to music', 'Reconnect', 'Safe shutdown', 'Set up AI chat', 'Sit down V', 'Stand up Z', 'Start listening', 'Start walking X', 'Stop walking C', 'Video', '{{ a.label }}', '{{ a.label }} {{ a.key }}', '{{ a.label }} {{ a.sub }} {{ a.key }}']
- links: ['Edit key map', 'Manage', 'See the commands and how listening works', 'Setup: 1 of 4 steps done', "What recording does and doesn't capture", '{{ h.label }} {{ h.value }} {{ h.sub }}']
- data labels: ['Battery', 'Servos', 'IMU', 'Board', 'Camera', 'ToF', 'Input', 'Space or the red Go limp button', 'Esc releases all', 'Stops if the page disconnects', 'One driver at a time', 'Walk scale', 'Head smoothing', 'Leg smoothing', 'Mouth opening', 'Head range', 'Servo stiffness P', 'Servo stiffness D', 'Torque limit']

## Phone controller  (Phone.dc.html, 844x390)
- h1: []
- buttons: ['Go limp', 'Sit down', 'Stand up', 'Stop', 'Walk', '{{ a.label }}', '{{ t.label }}']
- links: []

## Overview  (Overview.dc.html, 1440x1100)
- h1: ['duck-7c42 is {{ stateWord }}']
- cards (h2): ['Setup checklist', 'Health', 'Need AI to help you debug?']
- sections: ['Duck status', 'Setup checklist', 'Health', 'Debug with AI']
- buttons: ["Auto · robotd doesn't support it yet", 'Done', 'Go limp Space', 'Redo', 'Safe shutdown', 'Skip']
- links: ['Drive', 'Let AI connect to the duck (SSH)', 'Level check 0 of 3 stands', '{{ h.label }} {{ h.value }} {{ h.sub }}', '{{ s.cta }}']
- data labels: ['Battery', 'Servos', 'IMU', 'Board', 'Camera', 'ToF', 'Servo zero positions', 'IMU orientation', 'Write to robotd', 'Stand up, walk a few steps']

## Microphone  (Microphone.dc.html, 1440x1160)
- h1: ['Microphone']
- cards (h2): ['Connected devices', 'Microphone input', 'Voice Bluetooth', 'Echo self-test']
- sections: ['Voice service problem', 'Connected devices', 'Microphone input', 'Voice Bluetooth', 'Echo self-test']
- buttons: ["Auto · robotd doesn't support it yet", 'Check devices', 'Go limp Space', 'Retry', 'Safe shutdown', 'Search for Bluetooth headsets', 'Start echo self-test', 'Stop self-test', '{{ o.label }} {{ o.sub }}']
- links: ['Compare pickup distance']

## Camera  (Camera.dc.html, 1440x880)
- h1: ['Camera']
- cards (h2): ['Live video', 'Status', 'Watch while you drive']
- sections: ['Camera connection problem', 'Live video', 'Camera status', 'Watch while driving']
- buttons: ["Auto · robotd doesn't support it yet", 'Camera {{ camWord }}', 'Enlarge', 'Go limp Space', 'Light {{ lightWord }}', 'Reconnect', 'Safe shutdown', 'Start preview', 'Stop preview']
- links: ['Open the Controller']
- data labels: ['Camera', 'Light', 'Signaling, port 8443', 'Config source', 'Reception', 'Actual image']

## ToF distance  (ToF.dc.html, 1440x1020)
- h1: ['ToF distance']
- cards (h2): ['Zones', 'Selected zone', 'Summary']
- sections: ['ToF sensor problem', 'Zone distances', 'Selected zone', 'Sensor summary']
- buttons: ["Auto · robotd doesn't support it yet", 'Go limp Space', 'Reload', 'Safe shutdown', 'ToF {{ tofWord }}', '{{ z.text }}']
- data labels: ['Valid zones', 'Nearest valid distance', 'Farthest valid distance', 'Updated at', 'Sensor rate']

## Servos  (Servos.dc.html, 1440x1550)
- h1: ['Servos']
- cards (h2): ['Whole duck', 'More', 'Center calibration', 'Servo list']
- sections: ['Connection', '3D view', 'Whole duck', 'More tools', 'Center calibration', 'Servo list']
- buttons: ['+', 'All torque off', 'All torque on', "Auto · robotd doesn't support it yet", 'Batch calibrate', 'Center', 'Center-calibrate this one', 'Follow drag {{ followWord }}', 'Go limp Space', 'Safe shutdown', 'Stop', 'Undo last', '{{ b.label }}', '{{ connLabel }}', '{{ s.id }} {{ s.short }}', '{{ v.label }}', '−']
- links: ['Advanced tools', 'Motion style', 'New servo ID', 'Saved poses']
- data labels: ['Online', 'Avg voltage', 'Refresh', 'Frame loss', 'Hold', 'All to zero position (2048)', 'Standing pose', 'Tuck', 'Align sliders', 'Lively mode', 'Scan again']

## IMU  (IMU.dc.html, 1440x1660)
- h1: ['IMU']
- cards (h2): ['Body tilt', 'Control and mount orientation', 'Standing calibration', 'IMU mount orientation', 'Level check', 'Chip']
- sections: ['Stale readings', 'Body tilt', 'IMU status', 'Standing calibration', 'IMU mount orientation', 'Level check', 'IMU chip']
- buttons: ["Auto · robotd doesn't support it yet", 'Check this stand', 'Clear', 'Disable (go limp)', 'Enable standing pose', 'Go limp Space', 'Import IMU orientation…', 'Mute {{ muteWord }}', 'Recalibrate orientation', 'Reload', 'Safe shutdown', 'Start capture', '{{ copyLabel }}', '{{ d.label }}']
- links: ['Set the IMU type by hand', 'Show the mount quaternion', "Why not just Studio's standing calibration?"]
- data labels: ['Direction', 'Chip', 'Reading', 'Mount orientation', 'Stand ']

## Motion  (Motion.dc.html, 1440x1300)
- h1: ['Motion']
- cards (h2): ['{{ selName }}', 'My motions', 'Keys', 'Walk and stand models']
- sections: ['Before you change keys or motions', 'Selected motion', 'My motions', 'Keys', 'Walk and stand models']
- buttons: ['+ Import motion pack', "Auto · robotd doesn't support it yet", 'Go limp Space', 'Import motion pack', 'Restore default keys', 'Safe shutdown', 'Set key', '{{ m.name }} {{ m.sub }} {{ m.keys }}']
- links: ['Motion plaza', 'Open']

## Logs  (Logs.dc.html, 1440x1460)
- h1: ['Logs']
- cards (h2): ['Entries']
- sections: ['Filters', 'Log entries']
- buttons: ["Auto · robotd doesn't support it yet", 'Export diagnostics bundle', 'Go limp Space', 'Only warnings and errors', 'Safe shutdown', '{{ c.label }} {{ c.count }}', '{{ copyLabel }}']

## Settings  (Settings.dc.html, 1440x1130)
- h1: ['Settings']
- cards (h2): ["This duck's addresses", 'WiFi', 'Phone HTTPS certificate', 'Web login password', 'SSH system password', 'Let an AI assistant connect to the duck', 'Log out', 'Web page and voice software', 'robotd update (optional)', 'Battery', 'Connection', 'Text test chat', 'Models', 'Duck profile', 'Stage background', 'Backup', 'Shutdown', 'Logs and diagnostics']
- sections: ["This duck's addresses", 'WiFi', 'Phone HTTPS certificate', 'Web login password', 'SSH system password', 'Let an AI assistant connect', 'Log out', 'Web page and voice software', 'robotd update', 'Battery', 'AI chat connection', 'Text test chat', 'Models', 'Duck profile', 'Stage background', 'Backup', 'Shutdown', 'Logs and diagnostics']
- buttons: ['+', 'Add an SSH public key', 'Alert sound {{ beepWord }}', "Auto · robotd doesn't support it yet", 'Calculate', 'Change WiFi', 'Check for updates', 'Clear chat', 'Confirm install robotd', 'Copy', 'Copy connection notes', 'Delete connection', 'Download HTTPS certificate', 'Download update', 'Export backup', 'Export diagnostics bundle', 'Export duck profile (JSON)', 'Forget', 'Go limp Space', "I'm holding the duck, it is limp, and those are off: {{ holdWord }}", 'Import backup file', 'Log out', 'Open certificate separately', 'Open model manager', 'Re-verify', 'Recover unfinished robotd update', 'Refresh SSH status', 'Restore default', 'Roll back', 'Safe shutdown', 'Save', 'Save connection', 'Save web login password', 'Save weight', 'Send', 'Set as current', 'Test connection', 'Update now', 'Upload offline package', '{{ o.label }} {{ o.sub }}', '{{ s.label }}', '−']
- links: ['Open logs', 'Show large QR codes']

## Open on phone  (OpenOnPhone.dc.html, 1440x900)
- h1: ['Open on phone']
- cards (h2): ['iPhone and Mac', 'Any device, by IP', 'Windows PC', "If it doesn't open", 'On the phone']
- sections: ['iPhone and Mac', 'Any device, by IP', 'Windows PC', "If it doesn't open", 'On the phone']
- buttons: ["Auto · robotd doesn't support it yet", 'Copy address', 'Go limp Space', 'Safe shutdown']
- links: ['HTTPS certificate', 'Preview the phone controller']

## Phone · Overview  (PhoneOverview.dc.html, 390x844)
- h1: ['duck-7c42 is standing']
- cards (h2): ['Setup checklist']
- sections: ['Duck status', 'Health', 'Setup checklist']
- buttons: ['Do it', 'Go limp']
- links: ['Drive', 'More', '{{ h.label }} {{ h.value }}']
- data labels: ['Battery', 'Servos', 'IMU', 'Board', 'Camera', 'ToF']

## Phone · Controller  (PhoneController.dc.html, 390x844)
- h1: []
- buttons: ['Go limp', 'Sit down', 'Stand up', 'Stop', 'Walk', '{{ a.label }}', '{{ t.label }}']
- links: ['More']

## Phone · Camera  (PhoneCamera.dc.html, 390x844)
- h1: ['Camera']
- sections: ['Camera status']
- buttons: ['Camera {{ camWord }}', 'Go limp', 'Light {{ lightWord }}', 'Reconnect', 'Start preview', 'Stop preview']
- links: ['More']
- data labels: ['Signaling, port 8443', 'Reception', 'Config source']

## Phone · More  (PhoneMore.dc.html, 390x844)
- h1: ['More']
- sections: ['Pages']
- buttons: ['Go limp', 'Light mode {{ lightModeWord }}', 'Safe shutdown']
- links: ['IMU Tilt 3.8° · orientation confirmed', 'Logs 3 warnings today', 'Microphone Voice service not reachable', 'More', 'Motion 6 built-in motions', 'Servos 15 / 15 · hottest 44 °C', 'Settings WiFi, battery, updates', 'ToF Sensor unavailable']
