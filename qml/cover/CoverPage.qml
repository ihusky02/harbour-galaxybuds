import QtQuick 2.0
import Sailfish.Silica 1.0

CoverBackground {
    id: coverPage

    function batStr(v) {
        return (v >= 0 && v <= 100) ? (v + "%") : "--";
    }

    Column {
        anchors {
            top: parent.top
            left: parent.left
            right: parent.right
            topMargin: Theme.paddingLarge
            leftMargin: Theme.paddingMedium
            rightMargin: Theme.paddingMedium
        }
        spacing: Theme.paddingSmall

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "Buds3 Pro"
            font.pixelSize: Theme.fontSizeMedium
            color: Theme.highlightColor
            truncationMode: TruncationMode.Fade
        }

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: appWindow.connected ? appWindow.noiseControlLabel : "Disconnected"
            font.pixelSize: Theme.fontSizeSmall
            color: appWindow.connected ? Theme.primaryColor : Theme.secondaryColor
        }

        Item { width: 1; height: Theme.paddingSmall }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.paddingMedium

            Column {
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "L"
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryHighlightColor
                }
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: batStr(appWindow.batteryL)
                    font.pixelSize: Theme.fontSizeLarge
                    color: Theme.primaryColor
                }
            }

            Column {
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "R"
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryHighlightColor
                }
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: batStr(appWindow.batteryR)
                    font.pixelSize: Theme.fontSizeLarge
                    color: Theme.primaryColor
                }
            }
        }

        Label {
            visible: appWindow.batteryCase >= 0 && appWindow.batteryCase <= 100
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "Case: " + batStr(appWindow.batteryCase)
            font.pixelSize: Theme.fontSizeExtraSmall
            color: Theme.secondaryColor
        }

        Label {
            visible: appWindow.mediaActive && appWindow.mediaTitle.length > 0
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: appWindow.mediaTitle
            font.pixelSize: Theme.fontSizeExtraSmall
            color: Theme.highlightColor
            truncationMode: TruncationMode.Fade
        }
    }

    CoverActionList {
        CoverAction {
            iconSource: appWindow.mediaActive
                        ? (appWindow.mediaPlaying ? "image://theme/icon-cover-pause" : "image://theme/icon-cover-play")
                        : (appWindow.connected ? "image://theme/icon-cover-next" : "image://theme/icon-cover-refresh")
            onTriggered: {
                if (appWindow.mediaActive) {
                    appWindow.mediaPlayPause();
                } else if (appWindow.connected) {
                    appWindow.cycleNoiseControl();
                } else {
                    appWindow.connectDevice(appWindow.deviceMac);
                }
            }
        }
        CoverAction {
            iconSource: appWindow.mediaActive ? "image://theme/icon-cover-next" : "image://theme/icon-cover-refresh"
            onTriggered: {
                if (appWindow.mediaActive) {
                    appWindow.mediaNext();
                } else {
                    appWindow.refreshDevices();
                }
            }
        }
    }
}
