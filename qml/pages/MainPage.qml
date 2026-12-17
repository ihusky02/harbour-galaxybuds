import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: mainPage
    allowedOrientations: Orientation.All

    function fmtBat(v) {
        if (v < 0 || v > 100) return "--";
        return v + "%";
    }

    Connections {
        target: appWindow
        onNoiseControlModeChanged: ncCombo.currentIndex = appWindow.noiseControlMode
        onEqualizerModeChanged: eqCombo.currentIndex = appWindow.equalizerMode
        onAmbientVolumeChanged: ambSlider.value = appWindow.ambientVolume
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: contentColumn.height + Theme.paddingLarge * 2

        PullDownMenu {
            MenuItem {
                text: appWindow.connected ? "Disconnect earbuds" : "Connect to Galaxy Buds"
                enabled: !appWindow.connecting
                onClicked: {
                    if (appWindow.connected) {
                        appWindow.disconnectDevice();
                    } else {
                        appWindow.connectDevice(appWindow.deviceMac);
                    }
                }
            }
            MenuItem {
                text: appWindow.findMyBuds ? "Stop ringing earbuds" : "Find my earbuds"
                visible: appWindow.connected
                onClicked: appWindow.setFindMyBuds(!appWindow.findMyBuds)
            }
            MenuItem {
                text: "Refresh paired devices"
                onClicked: appWindow.refreshDevices()
            }
        }

        VerticalScrollDecorator {}

        Column {
            id: contentColumn
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: appWindow.deviceName
                description: appWindow.connecting
                             ? "Connecting..."
                             : (appWindow.connected
                                ? ("Connected" + (appWindow.firmware.length > 0 ? (" • " + appWindow.firmware) : ""))
                                : appWindow.statusText)
            }

            // --- Battery Status ---
            SectionHeader {
                text: "Battery level"
            }

            Row {
                width: parent.width - Theme.horizontalPageMargin * 2
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.paddingMedium

                // Left Earbud
                Column {
                    width: (parent.width - parent.spacing * 2) / 3
                    spacing: Theme.paddingSmall / 2

                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Left"
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryHighlightColor
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: fmtBat(appWindow.batteryL)
                        font.pixelSize: Theme.fontSizeExtraLarge
                        color: appWindow.chargingL
                               ? "#66e088"
                               : (appWindow.batteryL >= 0 && appWindow.batteryL <= 15
                                  ? "#ff5555"
                                  : Theme.highlightColor)
                    }
                    ProgressBar {
                        width: parent.width
                        leftMargin: Theme.paddingSmall
                        rightMargin: Theme.paddingSmall
                        minimumValue: 0
                        maximumValue: 100
                        value: appWindow.batteryL >= 0 ? appWindow.batteryL : 0
                        indeterminate: appWindow.connecting
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: appWindow.connected ? appWindow.placementL : "—"
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                    }
                }

                // Right Earbud
                Column {
                    width: (parent.width - parent.spacing * 2) / 3
                    spacing: Theme.paddingSmall / 2

                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Right"
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryHighlightColor
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: fmtBat(appWindow.batteryR)
                        font.pixelSize: Theme.fontSizeExtraLarge
                        color: appWindow.chargingR
                               ? "#66e088"
                               : (appWindow.batteryR >= 0 && appWindow.batteryR <= 15
                                  ? "#ff5555"
                                  : Theme.highlightColor)
                    }
                    ProgressBar {
                        width: parent.width
                        leftMargin: Theme.paddingSmall
                        rightMargin: Theme.paddingSmall
                        minimumValue: 0
                        maximumValue: 100
                        value: appWindow.batteryR >= 0 ? appWindow.batteryR : 0
                        indeterminate: appWindow.connecting
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: appWindow.connected ? appWindow.placementR : "—"
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                    }
                }

                // Charging Case
                Column {
                    width: (parent.width - parent.spacing * 2) / 3
                    spacing: Theme.paddingSmall / 2

                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Case"
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryHighlightColor
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: fmtBat(appWindow.batteryCase)
                        font.pixelSize: Theme.fontSizeExtraLarge
                        color: appWindow.chargingCase
                               ? "#66e088"
                               : (appWindow.batteryCase >= 0 && appWindow.batteryCase <= 15
                                  ? "#ff5555"
                                  : Theme.highlightColor)
                    }
                    ProgressBar {
                        width: parent.width
                        leftMargin: Theme.paddingSmall
                        rightMargin: Theme.paddingSmall
                        minimumValue: 0
                        maximumValue: 100
                        value: appWindow.batteryCase >= 0 ? appWindow.batteryCase : 0
                        indeterminate: appWindow.connecting
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: appWindow.chargingCase ? "Charging" : (appWindow.batteryCase >= 0 ? "Open" : "—")
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                    }
                }
            }

            // --- Quick Connect button when disconnected ---
            Button {
                visible: !appWindow.connected
                enabled: !appWindow.connecting
                anchors.horizontalCenter: parent.horizontalCenter
                text: appWindow.connecting ? "Connecting..." : "Connect to Galaxy Buds"
                onClicked: appWindow.connectDevice(appWindow.deviceMac)
            }

            Label {
                visible: !appWindow.connected
                         && !appWindow.connecting
                         && appWindow.statusText.length > 0
                         && appWindow.statusText !== "Disconnected"
                         && appWindow.statusText !== "Initializing..."
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryHighlightColor
                text: appWindow.statusText
            }

            // --- Noise Controls ---
            SectionHeader {
                text: "Noise controls"
            }

            ComboBox {
                id: ncCombo
                width: parent.width
                label: "Mode"
                enabled: appWindow.connected
                currentIndex: appWindow.noiseControlMode
                menu: ContextMenu {
                    MenuItem { text: "Off"; onClicked: appWindow.setNoiseControl(0) }
                    MenuItem { text: "Active noise canceling (ANC)"; onClicked: appWindow.setNoiseControl(1) }
                    MenuItem { text: "Ambient sound"; onClicked: appWindow.setNoiseControl(2) }
                    MenuItem { text: "Adaptive"; onClicked: appWindow.setNoiseControl(3) }
                }
            }

            Slider {
                id: ambSlider
                width: parent.width
                enabled: appWindow.connected
                visible: appWindow.noiseControlMode === 2
                label: "Ambient sound volume"
                minimumValue: 0
                maximumValue: 2
                stepSize: 1
                value: appWindow.ambientVolume
                valueText: value === 0 ? "Low" : (value === 1 ? "Medium" : "High")
                onReleased: appWindow.setAmbientVolume(Math.round(value))
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.voiceDetect
                text: "Voice detect"
                description: "Automatically switches to ambient sound when you start speaking"
                onClicked: appWindow.setVoiceDetect(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.sirenDetect
                text: "Siren detect (Buds3 Pro)"
                description: "Lets emergency sirens and alarms pass through automatically"
                onClicked: appWindow.setSirenDetect(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.ancWithOneEarbud
                text: "Noise controls with one earbud"
                description: "Allow using ANC while wearing only a single earbud"
                onClicked: appWindow.setAncOneEarbud(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.extraHighAmbient
                text: "Extra-high ambient volume"
                description: "Boosts microphone sensitivity in ambient sound mode"
                onClicked: appWindow.setExtraHighAmbient(!checked)
            }

            // --- Sound & Equalizer ---
            SectionHeader {
                text: "Sound & equalizer"
            }

            ComboBox {
                id: eqCombo
                width: parent.width
                label: "Equalizer (EQ)"
                enabled: appWindow.connected
                currentIndex: appWindow.equalizerMode
                menu: ContextMenu {
                    MenuItem { text: "Normal"; onClicked: appWindow.setEqualizer(0) }
                    MenuItem { text: "Bass boost"; onClicked: appWindow.setEqualizer(1) }
                    MenuItem { text: "Soft"; onClicked: appWindow.setEqualizer(2) }
                    MenuItem { text: "Dynamic"; onClicked: appWindow.setEqualizer(3) }
                    MenuItem { text: "Clear"; onClicked: appWindow.setEqualizer(4) }
                    MenuItem { text: "Treble boost"; onClicked: appWindow.setEqualizer(5) }
                }
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.gamingMode
                text: "Gaming mode (low latency)"
                description: "Minimizes Bluetooth audio delay for videos and games"
                onClicked: appWindow.setGamingMode(!checked)
            }

            // --- Android & Media Playback Control ---
            SectionHeader {
                text: "Android & media playback"
            }

            Rectangle {
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                height: mediaCol.height + Theme.paddingLarge
                radius: Theme.paddingSmall
                color: Theme.rgba(Theme.highlightBackgroundColor, 0.14)

                Column {
                    id: mediaCol
                    anchors {
                        left: parent.left
                        right: parent.right
                        verticalCenter: parent.verticalCenter
                        margins: Theme.paddingMedium
                    }
                    spacing: Theme.paddingSmall

                    Label {
                        width: parent.width
                        text: appWindow.mediaActive
                              ? ((appWindow.mediaApp || "Android Media") + (appWindow.mediaPlaying ? " • Playing" : " • Paused"))
                              : (appWindow.mediaAvailable ? "No active Android media player" : "Media playback controls")
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: appWindow.mediaPlaying ? Theme.highlightColor : Theme.secondaryColor
                        truncationMode: TruncationMode.Fade
                    }

                    Label {
                        visible: appWindow.mediaTitle.length > 0
                        width: parent.width
                        text: appWindow.mediaTitle
                        font.pixelSize: Theme.fontSizeMedium
                        color: Theme.primaryColor
                        truncationMode: TruncationMode.Fade
                    }

                    Label {
                        visible: appWindow.mediaArtist.length > 0
                        width: parent.width
                        text: appWindow.mediaArtist + (appWindow.mediaAlbum.length > 0 ? " — " + appWindow.mediaAlbum : "")
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryColor
                        truncationMode: TruncationMode.Fade
                    }

                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: Theme.paddingLarge * 1.5

                        IconButton {
                            icon.source: "image://theme/icon-m-previous"
                            onClicked: appWindow.mediaPrevious()
                        }

                        IconButton {
                            icon.source: appWindow.mediaPlaying
                                         ? "image://theme/icon-m-pause"
                                         : "image://theme/icon-m-play"
                            onClicked: appWindow.mediaPlayPause()
                        }

                        IconButton {
                            icon.source: "image://theme/icon-m-next"
                            onClicked: appWindow.mediaNext()
                        }
                    }
                }
            }

            TextSwitch {
                automaticCheck: false
                checked: appWindow.androidMediaControl
                text: "Control Android media players"
                description: "Route earbud stem pinches (1x Play/Pause, 2x Next, 3x Previous) & auto-pause to YouTube Music, Spotify, and other Android apps"
                onClicked: appWindow.setAndroidMediaControl(!checked)
            }

            // --- Controls & Extras ---
            SectionHeader {
                text: "Controls & features"
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.touchpadLock
                text: "Lock touch & pinch controls"
                description: "Disables accidental pinch and swipe gestures on the stems"
                onClicked: appWindow.setTouchLock(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected && !appWindow.touchpadLock
                automaticCheck: false
                checked: appWindow.singleTapOn
                text: "Single pinch: Play / Pause"
                description: "Pinch once to play or pause media"
                onClicked: appWindow.setSingleTap(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected && !appWindow.touchpadLock
                automaticCheck: false
                checked: appWindow.doubleTapOn
                text: "Double pinch: Next track"
                description: "Quickly pinch twice to skip forward to the next track (and answer/end calls)"
                onClicked: appWindow.setDoubleTap(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected && !appWindow.touchpadLock
                automaticCheck: false
                checked: appWindow.tripleTapOn
                text: "Triple pinch: Previous track"
                description: "Quickly pinch three times to go back to the previous track"
                onClicked: appWindow.setTripleTap(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected && !appWindow.touchpadLock
                automaticCheck: false
                checked: appWindow.touchHoldOn
                text: "Pinch & hold: Noise controls"
                description: "Pinch and hold the stem to cycle noise control modes"
                onClicked: appWindow.setTouchHold(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.autoPause
                text: "Auto-pause when earbud removed"
                description: "Pauses media playback when you take one earbud out"
                onClicked: appWindow.setAutoPause(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.sidetone
                text: "Ambient sound during calls"
                description: "Hear your own voice more naturally during phone calls"
                onClicked: appWindow.setSidetone(!checked)
            }

            TextSwitch {
                enabled: appWindow.connected
                automaticCheck: false
                checked: appWindow.seamlessConnection
                text: "Seamless earbud connection"
                description: "Switch quickly between previously paired devices"
                onClicked: appWindow.setSeamlessConnection(!checked)
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                enabled: appWindow.connected
                text: appWindow.findMyBuds ? "Stop ringing earbuds" : "Find my earbuds"
                onClicked: appWindow.setFindMyBuds(!appWindow.findMyBuds)
            }

            // --- Paired Bluetooth Devices ---
            SectionHeader {
                text: "Paired Bluetooth devices"
            }

            Label {
                visible: appWindow.btDevices.length === 0
                x: Theme.horizontalPageMargin
                width: parent.width - Theme.horizontalPageMargin * 2
                wrapMode: Text.WordWrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.secondaryColor
                text: "No paired Bluetooth devices found. Pair your Galaxy Buds3 Pro in Settings -> Bluetooth, then pull down and select \"Refresh paired devices\"."
            }

            Repeater {
                model: appWindow.btDevices
                delegate: BackgroundItem {
                    width: contentColumn.width
                    height: Theme.itemSizeMedium
                    enabled: !appWindow.connecting
                    onClicked: appWindow.connectDevice(modelData.address)

                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        x: Theme.horizontalPageMargin
                        width: parent.width - Theme.horizontalPageMargin * 2

                        Label {
                            text: modelData.name + (modelData.isBuds ? " (Galaxy Buds)" : "")
                            color: (appWindow.connected && appWindow.deviceMac === modelData.address)
                                   ? Theme.highlightColor
                                   : Theme.primaryColor
                            truncationMode: TruncationMode.Fade
                            width: parent.width
                        }
                        Label {
                            text: modelData.address + (modelData.btConnected ? " • Bluetooth active" : " • Paired")
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.secondaryColor
                        }
                    }
                }
            }
        }
    }
}
