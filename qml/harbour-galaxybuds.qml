import QtQuick 2.0
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.5
import "pages"
import "cover"

ApplicationWindow {
    id: appWindow
    initialPage: Component { MainPage {} }
    cover: Component { CoverPage {} }
    allowedOrientations: defaultAllowedOrientations

    property bool connected: false
    property bool connecting: false
    property string deviceName: "Galaxy Buds3 Pro"
    property string deviceMac: ""
    property string statusText: "Initializing..."

    property int batteryL: -1
    property int batteryR: -1
    property int batteryCase: -1
    property bool chargingL: false
    property bool chargingR: false
    property bool chargingCase: false
    property string placementL: "Disconnected"
    property string placementR: "Disconnected"

    property int noiseControlMode: 0
    property string noiseControlLabel: "Off"
    property int ambientVolume: 1
    property bool extraHighAmbient: false
    property bool ancHigh: true
    property bool ancWithOneEarbud: false
    property bool voiceDetect: false
    property bool sirenDetect: false

    property int equalizerMode: 0
    property bool touchpadLock: false
    property bool gamingMode: false
    property bool sidetone: false
    property bool autoPause: false
    property bool seamlessConnection: true
    property bool findMyBuds: false
    property string firmware: ""
    property var btDevices: []

    property bool syncingFromBackend: false

    function applyState(s) {
        if (!s) return;
        syncingFromBackend = true;
        connected = !!s.connected;
        connecting = !!s.connecting;
        if (s.deviceName !== undefined) deviceName = s.deviceName;
        if (s.deviceMac !== undefined) deviceMac = s.deviceMac;
        if (s.statusText !== undefined) statusText = s.statusText;
        if (s.batteryL !== undefined) batteryL = s.batteryL;
        if (s.batteryR !== undefined) batteryR = s.batteryR;
        if (s.batteryCase !== undefined) batteryCase = s.batteryCase;
        chargingL = !!s.chargingL;
        chargingR = !!s.chargingR;
        chargingCase = !!s.chargingCase;
        if (s.placementL !== undefined) placementL = s.placementL;
        if (s.placementR !== undefined) placementR = s.placementR;
        if (s.noiseControlMode !== undefined) noiseControlMode = s.noiseControlMode;
        if (s.noiseControlLabel !== undefined) noiseControlLabel = s.noiseControlLabel;
        if (s.ambientVolume !== undefined) ambientVolume = s.ambientVolume;
        extraHighAmbient = !!s.extraHighAmbient;
        ancHigh = !!s.ancHigh;
        ancWithOneEarbud = !!s.ancWithOneEarbud;
        voiceDetect = !!s.voiceDetect;
        sirenDetect = !!s.sirenDetect;
        if (s.equalizerMode !== undefined) equalizerMode = s.equalizerMode;
        touchpadLock = !!s.touchpadLock;
        gamingMode = !!s.gamingMode;
        sidetone = !!s.sidetone;
        autoPause = !!s.autoPause;
        seamlessConnection = !!s.seamlessConnection;
        findMyBuds = !!s.findMyBuds;
        if (s.firmware !== undefined) firmware = s.firmware;
        if (s.devices !== undefined) btDevices = s.devices;
        syncingFromBackend = false;
    }

    Python {
        id: py
        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("../python"));
            setHandler("stateChanged", function(st) {
                appWindow.applyState(st);
            });
            importModule("buds_backend", function() {
                call("buds_backend.init", [], function(st) {
                    appWindow.applyState(st);
                    // Auto-connect if paired Galaxy Buds are present
                    if (st && st.devices) {
                        for (var i = 0; i < st.devices.length; i++) {
                            if (st.devices[i].isBuds) {
                                call("buds_backend.connect", [st.devices[i].address], function() {});
                                break;
                            }
                        }
                    }
                });
            });
        }
        onError: {
            appWindow.statusText = "Backend error: " + traceback;
        }
    }

    function refreshDevices() { py.call("buds_backend.refresh_devices", [], function() {}); }
    function connectDevice(mac) { py.call("buds_backend.connect", [mac || ""], function() {}); }
    function disconnectDevice() { py.call("buds_backend.disconnect", [], function() {}); }
    function setNoiseControl(m) { if (!syncingFromBackend) py.call("buds_backend.set_noise_control", [m], function() {}); }
    function cycleNoiseControl() { py.call("buds_backend.cycle_noise_control", [], function() {}); }
    function setAmbientVolume(v) { if (!syncingFromBackend) py.call("buds_backend.set_ambient_volume", [v], function() {}); }
    function setExtraHighAmbient(v) { if (!syncingFromBackend) py.call("buds_backend.set_extra_high_ambient", [v], function() {}); }
    function setAncLevel(v) { if (!syncingFromBackend) py.call("buds_backend.set_anc_level", [v], function() {}); }
    function setAncOneEarbud(v) { if (!syncingFromBackend) py.call("buds_backend.set_anc_one_earbud", [v], function() {}); }
    function setVoiceDetect(v) { if (!syncingFromBackend) py.call("buds_backend.set_voice_detect", [v], function() {}); }
    function setSirenDetect(v) { if (!syncingFromBackend) py.call("buds_backend.set_siren_detect", [v], function() {}); }
    function setEqualizer(m) { if (!syncingFromBackend) py.call("buds_backend.set_equalizer", [m], function() {}); }
    function setTouchLock(v) { if (!syncingFromBackend) py.call("buds_backend.set_touch_lock", [v], function() {}); }
    function setGamingMode(v) { if (!syncingFromBackend) py.call("buds_backend.set_gaming_mode", [v], function() {}); }
    function setSidetone(v) { if (!syncingFromBackend) py.call("buds_backend.set_sidetone", [v], function() {}); }
    function setAutoPause(v) { if (!syncingFromBackend) py.call("buds_backend.set_auto_pause", [v], function() {}); }
    function setSeamlessConnection(v) { if (!syncingFromBackend) py.call("buds_backend.set_seamless_connection", [v], function() {}); }
    function setFindMyBuds(v) { if (!syncingFromBackend) py.call("buds_backend.set_find_my_buds", [v], function() {}); }

    Component.onDestruction: {
        py.call("buds_backend.disconnect", [], function() {});
    }
}
