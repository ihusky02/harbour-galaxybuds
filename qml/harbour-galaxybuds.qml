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
    property bool singleTapOn: true
    property bool doubleTapOn: true
    property bool tripleTapOn: true
    property bool touchHoldOn: true
    property bool gamingMode: false
    property bool sidetone: false
    property bool autoPause: false
    property bool seamlessConnection: true
    property bool findMyBuds: false
    property string firmware: ""
    property var btDevices: []

    property bool androidMediaControl: true
    property bool mediaAvailable: false
    property bool mediaActive: false
    property bool mediaPlaying: false
    property string mediaApp: ""
    property string mediaTitle: ""
    property string mediaArtist: ""
    property string mediaAlbum: ""

    property bool backendReady: false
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
        if (s.singleTapOn !== undefined) singleTapOn = !!s.singleTapOn;
        if (s.doubleTapOn !== undefined) doubleTapOn = !!s.doubleTapOn;
        if (s.tripleTapOn !== undefined) tripleTapOn = !!s.tripleTapOn;
        if (s.touchHoldOn !== undefined) touchHoldOn = !!s.touchHoldOn;
        gamingMode = !!s.gamingMode;
        sidetone = !!s.sidetone;
        autoPause = !!s.autoPause;
        seamlessConnection = !!s.seamlessConnection;
        findMyBuds = !!s.findMyBuds;
        if (s.firmware !== undefined) firmware = s.firmware;
        if (s.devices !== undefined) btDevices = s.devices;
        if (s.androidMediaControl !== undefined) androidMediaControl = !!s.androidMediaControl;
        if (s.mediaAvailable !== undefined) mediaAvailable = !!s.mediaAvailable;
        if (s.mediaActive !== undefined) mediaActive = !!s.mediaActive;
        if (s.mediaPlaying !== undefined) mediaPlaying = !!s.mediaPlaying;
        if (s.mediaApp !== undefined) mediaApp = s.mediaApp;
        if (s.mediaTitle !== undefined) mediaTitle = s.mediaTitle;
        if (s.mediaArtist !== undefined) mediaArtist = s.mediaArtist;
        if (s.mediaAlbum !== undefined) mediaAlbum = s.mediaAlbum;
        syncingFromBackend = false;
    }

    Python {
        id: py
        Component.onCompleted: {
            var pyUrl = Qt.resolvedUrl("../python").toString();
            var pyPath = pyUrl.indexOf("file://") === 0 ? pyUrl.slice(7) : pyUrl;
            addImportPath(pyPath);
            addImportPath("/usr/share/harbour-galaxybuds/python");
            setHandler("stateChanged", function(st) {
                appWindow.applyState(st);
            });
            importModule("buds_backend", function() {
                appWindow.backendReady = true;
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

    function _call(fn, args) {
        if (!backendReady) return;
        py.call("buds_backend." + fn, args || [], function() {});
    }

    function refreshDevices() { _call("refresh_devices", []); }
    function connectDevice(mac) { _call("connect", [mac || ""]); }
    function disconnectDevice() { _call("disconnect", []); }
    function setNoiseControl(m) { if (!syncingFromBackend) _call("set_noise_control", [m]); }
    function cycleNoiseControl() { _call("cycle_noise_control", []); }
    function setAmbientVolume(v) { if (!syncingFromBackend) _call("set_ambient_volume", [v]); }
    function setExtraHighAmbient(v) { if (!syncingFromBackend) _call("set_extra_high_ambient", [v]); }
    function setAncLevel(v) { if (!syncingFromBackend) _call("set_anc_level", [v]); }
    function setAncOneEarbud(v) { if (!syncingFromBackend) _call("set_anc_one_earbud", [v]); }
    function setVoiceDetect(v) { if (!syncingFromBackend) _call("set_voice_detect", [v]); }
    function setSirenDetect(v) { if (!syncingFromBackend) _call("set_siren_detect", [v]); }
    function setEqualizer(m) { if (!syncingFromBackend) _call("set_equalizer", [m]); }
    function setTouchLock(v) { if (!syncingFromBackend) _call("set_touch_lock", [v]); }
    function setSingleTap(v) { if (!syncingFromBackend) _call("set_single_tap", [v]); }
    function setDoubleTap(v) { if (!syncingFromBackend) _call("set_double_tap", [v]); }
    function setTripleTap(v) { if (!syncingFromBackend) _call("set_triple_tap", [v]); }
    function setTouchHold(v) { if (!syncingFromBackend) _call("set_touch_hold", [v]); }
    function setGamingMode(v) { if (!syncingFromBackend) _call("set_gaming_mode", [v]); }
    function setSidetone(v) { if (!syncingFromBackend) _call("set_sidetone", [v]); }
    function setAutoPause(v) { if (!syncingFromBackend) _call("set_auto_pause", [v]); }
    function setSeamlessConnection(v) { if (!syncingFromBackend) _call("set_seamless_connection", [v]); }
    function setFindMyBuds(v) { if (!syncingFromBackend) _call("set_find_my_buds", [v]); }
    function setAndroidMediaControl(v) { if (!syncingFromBackend) _call("set_android_media_control", [v]); }
    function mediaPlayPause() { _call("media_play_pause", []); }
    function mediaNext() { _call("media_next", []); }
    function mediaPrevious() { _call("media_previous", []); }
    function mediaRefresh() { _call("media_refresh", []); }

    Component.onDestruction: {
        if (backendReady) {
            py.call("buds_backend.disconnect", [], function() {});
        }
    }
}
