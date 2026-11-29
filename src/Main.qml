import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 980; height: 690
    minimumWidth: 680; minimumHeight: 530
    visible: true
    title: backend.filename ? backend.filename + " · ClariPixel" : "ClariPixel"
    color: theme.background
    Material.theme: theme.light ? Material.Light : Material.Dark
    Material.accent: theme.accent
    Material.background: theme.background
    Material.foreground: theme.foreground

    readonly property bool hasPhoto: backend.original.toString() !== ""
    readonly property bool hasResult: backend.result.toString() !== ""
    property bool showingResult: false
    property bool actualSize: false
    property string pendingAction: ""
    property bool allowClose: false
    property string lastResult: ""
    readonly property int factor: scale.currentIndex === 0 ? 2 : 4
    readonly property bool local: processor.currentIndex === 1
    readonly property bool canRun: hasPhoto && !backend.busy && (!local || backend.localReady)
    readonly property size displayedSize: showingResult ? backend.resultSize : backend.originalSize

    function act(action) {
        if (action === "open") backend.choose()
        else if (action === "enhance") backend.enhance(local, factor, creativity.value)
        else { allowClose = true; win.close() }
    }
    function request(action) {
        if (backend.dirty || (action === "close" && backend.busy)) {
            pendingAction = action
            discard.open()
        } else act(action)
    }
    onClosing: function(event) {
        if (!allowClose && (backend.dirty || backend.busy)) {
            event.accepted = false
            if (!backend.busy || backend.canStop) request("close")
        }
    }
    Connections {
        target: backend
        function onChanged() {
            if (win.lastResult !== backend.result.toString()) {
                win.lastResult = backend.result.toString()
                win.showingResult = win.hasResult
                win.actualSize = false
            }
        }
    }

    Shortcut { sequences: [StandardKey.Open]; enabled: !backend.busy && !discard.visible; onActivated: win.request("open") }
    Shortcut { sequences: [StandardKey.SaveAs, StandardKey.Save]; enabled: win.hasResult && !backend.busy && !discard.visible; onActivated: formatMenu.open() }
    Shortcut { sequence: "Space"; enabled: win.canRun && !discard.visible && !help.visible; onActivated: win.request("enhance") }
    Shortcut { sequence: "?"; onActivated: help.opened ? help.close() : help.open() }
    Shortcut { sequence: "Q"; enabled: !discard.visible; onActivated: win.close() }

    component ActionButton: Button {
        id: actionButton
        Material.roundedScale: theme.radius
        background: Rectangle {
            implicitHeight: 38
            radius: theme.radius
            color: actionButton.down || actionButton.highlighted
                ? Qt.alpha(theme.accent, 0.20) : Qt.alpha(theme.foreground, actionButton.hovered ? 0.12 : 0.06)
            border.color: actionButton.activeFocus ? theme.accent : Qt.alpha(theme.foreground, 0.2)
        }
    }
    component Primary: ActionButton {
        id: primary
        highlighted: true
        background: Rectangle {
            implicitHeight: 40
            radius: theme.radius
            opacity: primary.down ? 0.78 : 1
            color: primary.enabled ? theme.accent : Qt.alpha(theme.foreground, 0.12)
            border.color: primary.activeFocus ? theme.foreground : "transparent"
        }
        contentItem: Label {
            text: primary.text; font: primary.font
            color: primary.enabled ? theme.accentForeground : theme.foreground
            opacity: primary.enabled ? 1 : 0.45
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 9
        LayoutMirroring.enabled: Qt.application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true

        RowLayout {
            Layout.fillWidth: true
            Image { source: "qrc:/claripixel.svg"; sourceSize.width: 36; sourceSize.height: 36 }
            ColumnLayout {
                spacing: 0
                Layout.leftMargin: 6
                Label { text: "ClariPixel"; font.pixelSize: 24; font.weight: Font.DemiBold }
                Label { text: "Kandinsky ImageSR 2.0"; opacity: 0.72 }
            }
            Item { Layout.fillWidth: true }
            ActionButton {
                text: qsTr("Choose photo…"); visible: win.hasPhoto
                enabled: !backend.busy; onClicked: win.request("open")
            }
        }

        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: theme.radius
            color: Qt.tint(theme.background, Qt.alpha(theme.foreground, 0.035))
            border.color: Qt.alpha(theme.foreground, 0.22)
            ColumnLayout {
                anchors.centerIn: parent
                visible: !win.hasPhoto
                spacing: 8
                Image {
                    Layout.alignment: Qt.AlignHCenter; source: "qrc:/claripixel.svg"
                    sourceSize.width: 60; sourceSize.height: 60
                }
                Label {
                    Layout.alignment: Qt.AlignHCenter
                    text: qsTr("Choose a photo to enlarge"); font.pixelSize: 22
                }
                Label { Layout.alignment: Qt.AlignHCenter; text: "JPEG   /   PNG   /   WebP"; opacity: 0.7 }
                Primary {
                    Layout.alignment: Qt.AlignHCenter; text: qsTr("Choose photo…")
                    enabled: !backend.busy; onClicked: win.request("open")
                }
            }
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 12
                spacing: 4; visible: win.hasPhoto
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true; elide: Text.ElideMiddle
                        text: backend.filename; textFormat: Text.PlainText; font.bold: true
                    }
                    Label { text: win.displayedSize.width + " × " + win.displayedSize.height + " px"; opacity: 0.75 }
                }
                Flickable {
                    id: view
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    contentWidth: Math.max(width, photo.width)
                    contentHeight: Math.max(height, photo.height)
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.horizontal: ScrollBar {}
                    ScrollBar.vertical: ScrollBar {}
                    Image {
                        id: photo
                        source: win.showingResult ? backend.result : backend.original
                        width: win.actualSize ? win.displayedSize.width : view.width
                        height: win.actualSize ? win.displayedSize.height : view.height
                        x: Math.max(0, (view.width - width) / 2)
                        y: Math.max(0, (view.height - height) / 2)
                        sourceSize.width: win.actualSize ? win.displayedSize.width : Math.max(1, Math.round(view.width * Screen.devicePixelRatio))
                        autoTransform: true; asynchronous: true
                        fillMode: Image.PreserveAspectFit
                        cache: false
                    }
                }
                RowLayout {
                    ActionButton {
                        text: qsTr("Original"); flat: true; highlighted: !win.showingResult
                        onClicked: win.showingResult = false
                    }
                    ActionButton {
                        text: qsTr("Enhanced"); flat: true; highlighted: win.showingResult
                        enabled: win.hasResult; onClicked: win.showingResult = true
                    }
                    Item { Layout.fillWidth: true }
                    ActionButton {
                        text: win.actualSize ? qsTr("Fit to window") : "100%"
                        flat: true; onClicked: win.actualSize = !win.actualSize
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 14
            ColumnLayout {
                spacing: 0
                Label { text: qsTr("Process with"); opacity: 0.8 }
                ComboBox {
                    id: processor
                    model: [qsTr("Hugging Face"), qsTr("This computer")]
                    Component.onCompleted: currentIndex = backend.localReady ? 1 : 0
                    enabled: !backend.busy
                    Layout.preferredWidth: 184
                }
            }
            ColumnLayout {
                spacing: 0
                Label { text: qsTr("Scale"); opacity: 0.8 }
                ComboBox { id: scale; model: ["2×", "4×"]; enabled: !backend.busy; Layout.preferredWidth: 82 }
            }
            ColumnLayout {
                spacing: 0; Layout.fillWidth: true
                Label { text: qsTr("Creativity · %1").arg(creativity.value); opacity: 0.8 }
                Slider {
                    id: creativity
                    Layout.fillWidth: true; from: 0; to: 8; value: 4; stepSize: 1
                    snapMode: Slider.SnapAlways; enabled: !backend.busy
                    Accessible.name: qsTr("Creativity")
                    ToolTip.visible: hovered; ToolTip.text: qsTr("Lower values preserve more of the original detail.")
                }
            }
            Primary {
                objectName: "runButton"
                text: win.local && !backend.localReady ? qsTr("Set up local model") : qsTr("Enhance")
                enabled: win.local && !backend.localReady ? !backend.busy : win.canRun
                onClicked: win.local && !backend.localReady ? backend.setupLocal() : win.request("enhance")
            }
            ActionButton {
                id: saveButton
                text: qsTr("Save as…")
                enabled: win.hasResult && !backend.busy
                onClicked: formatMenu.open()
                Menu {
                    id: formatMenu
                    objectName: "formatMenu"
                    x: saveButton.width - width
                    y: -height
                    MenuItem { text: "PNG (.png)"; onTriggered: backend.saveAs("png") }
                    MenuItem { text: "JPEG (.jpg)"; onTriggered: backend.saveAs("jpg") }
                }
            }
        }
        Label {
            Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.78
            text: win.local ? (backend.localReady ? qsTr("Photos are processed on this computer.")
                    : qsTr("Setup downloads the 4.4 GB model and CUDA software, then tests your GPU."))
                    : qsTr("Enhance uploads the selected photo to Kandinsky Lab’s Hugging Face Space.")
        }
        Label {
            visible: win.hasPhoto && Math.max(backend.originalSize.width, backend.originalSize.height) * win.factor > 8192
            Layout.fillWidth: true; wrapMode: Text.WordWrap
            text: qsTr("The photo will be resized first to keep the longest output side within 8192 px.")
        }
        RowLayout {
            visible: backend.status.length > 0
            Layout.fillWidth: true
            BusyIndicator { running: backend.busy; visible: running; Layout.preferredWidth: 26; Layout.preferredHeight: 26 }
            Label {
                Layout.fillWidth: true; text: backend.status; textFormat: Text.PlainText
                wrapMode: Text.WrapAnywhere; maximumLineCount: 4; elide: Text.ElideRight
            }
            ActionButton { text: qsTr("Stop"); visible: backend.canStop; onClicked: backend.stop() }
        }
    }

    Dialog {
        id: discard; anchors.centerIn: Overlay.overlay; modal: true; focus: true
        title: backend.busy ? qsTr("Stop processing and close?") : qsTr("Discard the unsaved result?")
        standardButtons: Dialog.Cancel | Dialog.Discard
        onDiscarded: win.act(win.pendingAction)
    }
    Popup {
        id: help; objectName: "help"; anchors.centerIn: Overlay.overlay
        modal: true; focus: true; padding: 24
        ColumnLayout {
            Label { text: qsTr("Keyboard shortcuts"); font.bold: true }
            Label { text: qsTr("Ctrl+O   Choose photo") }
            Label { text: qsTr("Space   Enhance") }
            Label { text: qsTr("Ctrl+S   Save as") }
            Label { text: qsTr("Q   Quit") }
        }
    }
}
