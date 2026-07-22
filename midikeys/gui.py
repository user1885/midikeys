"""MidiKeys graphical interface (PyQt6)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QFont, QKeyEvent, QKeySequence, QShortcut
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import engine, theme
from .config import (
    KIND_LABELS,
    MODE_LABELS,
    Mapping,
    Profile,
    Settings,
    config_path,
    note_name,
)
from .icon import ACTIVE, IDLE, OFFLINE, app_icon
from .keynames import NAME_BY_VK, format_combo, parse_combo
from .keysend import KeyController

KIND_ORDER = ("note", "cc", "program", "pitch")
ANY_CHANNEL = -1  # QComboBox value for "any channel" (Mapping.channel = None)


class Bridge(QObject):
    """Bridge from the MIDI thread to the UI thread: Qt signals are thread-safe."""

    log = pyqtSignal(str)
    midi = pyqtSignal(str)
    learned = pyqtSignal(object)


class KeyCaptureEdit(QLineEdit):
    """Field that records the pressed key combination."""

    captured = pyqtSignal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText('click "Record" and enter a combination')
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._capturing = False
        self._order: list[str] = []
        self._held: set[str] = set()

    def start_capture(self) -> None:
        self._capturing = True
        self._order.clear()
        self._held.clear()
        self.setText("")
        self.setPlaceholderText("press keys...")
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.grabKeyboard()

    def stop_capture(self) -> None:
        if not self._capturing:
            return
        self._capturing = False
        self.releaseKeyboard()
        self.setPlaceholderText('click "Record" and enter a combination')
        self.captured.emit(list(self._order))

    @property
    def capturing(self) -> bool:
        return self._capturing

    def event(self, event: QEvent) -> bool:
        # Intercept Tab, Esc, and system shortcuts while recording is active.
        if self._capturing and event.type() in (
            QEvent.Type.KeyPress,
            QEvent.Type.KeyRelease,
            QEvent.Type.ShortcutOverride,
        ):
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            assert isinstance(event, QKeyEvent)
            if event.isAutoRepeat():
                return True
            name = NAME_BY_VK.get(event.nativeVirtualKey())
            if name:
                if event.type() == QEvent.Type.KeyPress:
                    if name not in self._order:
                        self._order.append(name)
                    self._held.add(name)
                    self.setText(format_combo(self._order))
                else:
                    self._held.discard(name)
                    if not self._held and self._order:
                        self.stop_capture()
            return True
        return super().event(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 (Qt style)
        self.stop_capture()
        super().focusOutEvent(event)

    def keys(self) -> list[str]:
        return parse_combo(self.text())


class MappingDialog(QDialog):
    """Create/edit mapping dialog."""

    def __init__(self, parent: "MainWindow", mapping: Mapping | None = None) -> None:
        super().__init__(parent)
        self.app = parent
        self.source = mapping or Mapping()
        self.result_mapping: Mapping | None = None
        self._learning = False
        self.setWindowTitle("Mapping" if mapping else "New mapping")
        self.setMinimumWidth(420)
        self._build()
        self._load(self.source)

    def _build(self) -> None:
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_kind = QComboBox()
        for kind in KIND_ORDER:
            self.combo_kind.addItem(KIND_LABELS[kind], kind)
        self.combo_kind.currentIndexChanged.connect(self._sync_kind)
        form.addRow("Event type:", self.combo_kind)

        value_row = QHBoxLayout()
        self.spin_value = QSpinBox()
        self.spin_value.setRange(0, 127)
        self.spin_value.valueChanged.connect(self._sync_kind)
        self.lbl_note = QLabel()
        self.lbl_note.setStyleSheet("color: palette(mid);")
        value_row.addWidget(self.spin_value)
        value_row.addWidget(self.lbl_note)
        value_row.addStretch(1)
        form.addRow("Number:", value_row)

        self.combo_channel = QComboBox()
        self.combo_channel.addItem("Any", ANY_CHANNEL)  # None cannot be found through findData
        for channel in range(16):
            self.combo_channel.addItem(str(channel + 1), channel)
        form.addRow("Channel:", self.combo_channel)

        self.spin_threshold = QSpinBox()
        self.spin_threshold.setRange(1, 127)
        self.lbl_threshold = QLabel("Threshold (0-127):")
        form.addRow(self.lbl_threshold, self.spin_threshold)

        self.btn_learn = QPushButton("Learn from MIDI")
        self.btn_learn.clicked.connect(self._learn)
        form.addRow("", self.btn_learn)

        keys_row = QHBoxLayout()
        self.edit_keys = KeyCaptureEdit()
        self.edit_keys.captured.connect(lambda _keys: self.btn_capture.setText("Record"))
        self.btn_capture = QPushButton("Record")
        self.btn_capture.clicked.connect(self._capture)
        keys_row.addWidget(self.edit_keys, 1)
        keys_row.addWidget(self.btn_capture)
        form.addRow("Keys:", keys_row)

        mode_row = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_buttons: dict[str, QRadioButton] = {}
        for mode, label in MODE_LABELS.items():
            button = QRadioButton(label)
            self.mode_group.addButton(button)
            self.mode_buttons[mode] = button
            mode_row.addWidget(button)
        mode_row.addStretch(1)
        form.addRow("Mode:", mode_row)

        self.edit_comment = QLineEdit()
        form.addRow("Comment:", self.edit_comment)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Save")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancel")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        hint = QLabel(
            'Tip: "Hold" keeps the key down while the note is sounding; '
            '"Tap" sends a short tap.'
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")
        layout.addWidget(hint)
        layout.addWidget(buttons)

    # --- data ----------------------------------------------------------
    def _load(self, mapping: Mapping) -> None:
        self.combo_kind.setCurrentIndex(self.combo_kind.findData(mapping.kind))
        self.spin_value.setValue(mapping.value)
        self._set_channel(mapping.channel)
        self.spin_threshold.setValue(mapping.threshold)
        self.edit_keys.setText(format_combo(mapping.keys) if mapping.keys else "")
        self.mode_buttons.get(mapping.mode, self.mode_buttons["hold"]).setChecked(True)
        self.edit_comment.setText(mapping.comment)
        self._sync_kind()

    def _kind(self) -> str:
        return self.combo_kind.currentData()

    def _set_channel(self, channel: int | None) -> None:
        data = ANY_CHANNEL if channel is None else channel
        self.combo_channel.setCurrentIndex(max(0, self.combo_channel.findData(data)))

    def _channel(self) -> int | None:
        data = self.combo_channel.currentData()
        return None if data == ANY_CHANNEL else int(data)

    def _sync_kind(self) -> None:
        kind = self._kind()
        threshold_used = kind in ("cc", "pitch")
        self.spin_threshold.setEnabled(threshold_used)
        self.lbl_threshold.setEnabled(threshold_used)
        self.spin_value.setEnabled(kind != "pitch")
        self.lbl_note.setText(note_name(self.spin_value.value()) if kind == "note" else "")

    # --- learning --------------------------------------------------------
    def _learn(self) -> None:
        if self._learning:
            self._stop_learn()
            return
        if not self.app.engine.device:
            QMessageBox.warning(
                self, "No device", "Connect a MIDI device in the main window first."
            )
            return
        self._learning = True
        self.btn_learn.setText("Play a note on the MIDI device...  (cancel)")
        self.app.bridge.learned.connect(self._learned)
        self.app.engine.learn_next(self.app.bridge.learned.emit)

    def _stop_learn(self) -> None:
        if not self._learning:
            return
        self._learning = False
        self.app.engine.learn_next(None)
        try:
            self.app.bridge.learned.disconnect(self._learned)
        except TypeError:
            pass
        self.btn_learn.setText("Learn from MIDI")

    def _learned(self, template: Mapping) -> None:
        self.combo_kind.setCurrentIndex(self.combo_kind.findData(template.kind))
        self.spin_value.setValue(template.value)
        self._set_channel(template.channel)
        if template.mode == "tap":
            self.mode_buttons["tap"].setChecked(True)
        self._sync_kind()
        self._stop_learn()

    def _capture(self) -> None:
        if self.edit_keys.capturing:
            self.edit_keys.stop_capture()
        else:
            self.btn_capture.setText("Press keys...")
            self.edit_keys.start_capture()

    # --- result ------------------------------------------------------------
    def _accept(self) -> None:
        self.edit_keys.stop_capture()
        keys = self.edit_keys.keys()
        if not keys:
            QMessageBox.warning(
                self, "No keys", 'Specify at least one key (the "Record" button).'
            )
            return
        mode = next(m for m, b in self.mode_buttons.items() if b.isChecked())
        self.result_mapping = Mapping(
            kind=self._kind(),
            value=self.spin_value.value(),
            channel=self._channel(),
            keys=keys,
            mode=mode,
            threshold=self.spin_threshold.value(),
            enabled=self.source.enabled,
            comment=self.edit_comment.text().strip(),
        )
        self.accept()

    def done(self, result: int) -> None:
        self._stop_learn()
        super().done(result)


class MainWindow(QMainWindow):
    """Main window."""

    COLUMNS = ("On", "MIDI event", "Keys", "Mode", "Comment")

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("MidiKeys - MIDI to keyboard")
        self.resize(900, 680)
        self.setWindowIcon(app_icon(IDLE))

        self._quitting = False       # True means really quit instead of going to tray
        self._tray_state: str | None = None
        self._tray_hint_shown = False

        self.settings = Settings.load()
        self.settings.theme = theme.apply(QApplication.instance(), self.settings.theme)
        self.keys = KeyController(tap_duration=self.settings.tap_duration)
        self.bridge = Bridge()
        self.engine = engine.MidiEngine(self.keys, log=self.bridge.log.emit)
        self.engine.on_event = self.bridge.midi.emit
        self.engine.min_velocity = self.settings.min_velocity

        self.bridge.log.connect(self._log)
        self.bridge.midi.connect(self._on_midi_event)

        self._build()
        self._build_tray()
        self._refresh_devices()
        self.engine.set_mappings(self.settings.mappings)
        self._refresh_profiles()
        self._refresh_table()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_status)
        self.timer.start(150)

        if self.settings.device and self.settings.device in engine.list_devices():
            self.combo_device.setCurrentText(self.settings.device)
            self._connect()
            if self.settings.autostart:
                self.btn_arm.setChecked(True)

    # --- layout --------------------------------------------------------
    def _build(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 8)
        layout.setSpacing(10)

        # device
        device_box = QGroupBox("MIDI device")
        device_row = QHBoxLayout(device_box)
        self.combo_device = QComboBox()
        self.combo_device.setMinimumWidth(320)
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self._refresh_devices)
        self.btn_connect = QPushButton("Connect")
        self.btn_connect.clicked.connect(self._connect)
        self.lbl_device = QLabel("Not connected")
        device_row.addWidget(self.combo_device, 1)
        device_row.addWidget(self.btn_refresh)
        device_row.addWidget(self.btn_connect)
        device_row.addWidget(self.lbl_device)
        layout.addWidget(device_box)

        # translation controls
        control = QHBoxLayout()
        self.btn_arm = QPushButton("Enable translation")
        self.btn_arm.setCheckable(True)
        self.btn_arm.setMinimumHeight(34)
        self.btn_arm.toggled.connect(self._toggle_armed)
        self.btn_panic = QPushButton("Panic (release all)")
        self.btn_panic.clicked.connect(self._panic)
        self.spin_velocity = QSpinBox()
        self.spin_velocity.setRange(1, 127)
        self.spin_velocity.setValue(self.settings.min_velocity)
        self.spin_velocity.valueChanged.connect(self._apply_velocity)
        self.chk_monitor = QCheckBox("MIDI monitor")
        self.chk_monitor.setChecked(True)
        self.chk_tray = QCheckBox("Minimize to tray")
        self.chk_tray.setToolTip(
            "Closing and minimizing the window hides the program in the notification area "
            '("hidden icons" on the right side of the taskbar); translation keeps running.'
        )
        self.chk_tray.setChecked(self.settings.minimize_to_tray)
        self.chk_tray.toggled.connect(self._apply_tray_setting)
        control.addWidget(self.btn_arm)
        control.addWidget(self.btn_panic)
        control.addSpacing(16)
        control.addWidget(QLabel("Min. velocity:"))
        control.addWidget(self.spin_velocity)
        control.addStretch(1)
        control.addWidget(self.chk_tray)
        control.addWidget(self.chk_monitor)
        layout.addLayout(control)

        # mapping table
        table_box = QGroupBox("Mappings")
        table_layout = QVBoxLayout(table_box)

        # profile selection
        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel("Profile:"))
        self.combo_profile = QComboBox()
        self.combo_profile.setMinimumWidth(240)
        self.combo_profile.setToolTip("Mapping sets; can be switched at runtime (Ctrl+Tab)")
        # activated, not currentIndexChanged: only react to user selections
        self.combo_profile.activated.connect(self._switch_profile)
        profile_row.addWidget(self.combo_profile)
        for text, slot in (
            ("Create", self._add_profile),
            ("Copy", self._copy_profile),
            ("Rename", self._rename_profile),
            ("Delete", self._delete_profile),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            profile_row.addWidget(button)
        profile_row.addStretch(1)
        table_layout.addLayout(profile_row)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, len(self.COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit_mapping)
        self.table.itemChanged.connect(self._on_item_changed)
        table_layout.addWidget(self.table)

        buttons = QHBoxLayout()
        for text, slot in (
            ("Add", self._add_mapping),
            ("Edit", self._edit_mapping),
            ("Delete", self._delete_mapping),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        buttons.addStretch(1)
        for text, slot in (("Import...", self._import), ("Export...", self._export)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        table_layout.addLayout(buttons)
        layout.addWidget(table_box, 3)

        # log
        log_box = QGroupBox("Log")
        log_layout = QVBoxLayout(log_box)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        self.log.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log)
        layout.addWidget(log_box, 2)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")

        # menu and shortcuts
        menu = self.menuBar().addMenu("File")
        for text, shortcut, slot in (
            ("Add mapping", "Ctrl+N", self._add_mapping),
            ("New profile", "Ctrl+Shift+N", self._add_profile),
            ("Next profile", "Ctrl+Tab", self._next_profile),
            ("Import profiles...", "Ctrl+O", self._import),
            ("Export profiles...", "Ctrl+S", self._export),
        ):
            action = QAction(text, self)
            action.setShortcut(shortcut)
            action.triggered.connect(slot)
            menu.addAction(action)
        view_menu = self.menuBar().addMenu("View")
        self.theme_actions: dict[str, QAction] = {}
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        for index, (key, label) in enumerate(theme.THEME_LABELS.items(), start=1):
            action = QAction(label, self, checkable=True)
            action.setShortcut(f"Ctrl+{index}")
            action.setChecked(key == self.settings.theme)
            action.triggered.connect(lambda _checked, k=key: self._apply_theme(k))
            theme_group.addAction(action)
            view_menu.addAction(action)
            self.theme_actions[key] = action

        menu.addSeparator()
        hide_action = QAction("Minimize to tray", self)
        hide_action.setShortcut("Ctrl+H")
        hide_action.triggered.connect(self.hide_to_tray)
        menu.addAction(hide_action)
        quit_action = QAction("Exit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.quit_app)
        menu.addAction(quit_action)

        # Ctrl+Tab is already attached to the "Next profile" menu item, so do not bind it again.
        QShortcut(QKeySequence("F12"), self, activated=self._panic)

    # --- theme ------------------------------------------------------------
    def _apply_theme(self, name: str) -> None:
        applied = theme.apply(QApplication.instance(), name)
        self.settings.theme = applied
        action = getattr(self, "theme_actions", {}).get(applied)
        if action is not None:
            action.setChecked(True)
        self.settings.save()
        self._log(f"Theme: {theme.THEME_LABELS[applied]}")

    # --- profiles ---------------------------------------------------------
    def _refresh_profiles(self) -> None:
        self.combo_profile.blockSignals(True)
        self.combo_profile.clear()
        self.combo_profile.addItems(self.settings.profile_names())
        self.combo_profile.setCurrentIndex(self.settings.active)
        self.combo_profile.blockSignals(False)
        self.setWindowTitle(f"MidiKeys - {self.settings.profile.name}")
        self._rebuild_profile_menu()

    def _rebuild_profile_menu(self) -> None:
        """Profile list in the tray icon menu: switch without opening the window."""
        menu = getattr(self, "menu_profiles", None)
        if menu is None:
            return
        menu.clear()
        self._profile_group = QActionGroup(menu)
        self._profile_group.setExclusive(True)
        for index, name in enumerate(self.settings.profile_names()):
            action = QAction(name, menu, checkable=True)
            action.setChecked(index == self.settings.active)
            action.triggered.connect(lambda _checked, i=index: self._switch_profile(i))
            self._profile_group.addAction(action)
            menu.addAction(action)

    def _switch_profile(self, index: int) -> None:
        if not 0 <= index < len(self.settings.profiles):
            return
        self.settings.active = index
        self.engine.set_mappings(self.settings.mappings)  # also releases held keys
        self._refresh_table()
        self._refresh_profiles()
        self.settings.save()
        profile = self.settings.profile
        self._log(f'Profile "{profile.name}": mappings: {len(profile.mappings)}')

    def _next_profile(self) -> None:
        if len(self.settings.profiles) > 1:
            self._switch_profile((self.settings.active + 1) % len(self.settings.profiles))

    def _ask_name(self, title: str, value: str) -> str | None:
        name, ok = QInputDialog.getText(self, title, "Profile name:", text=value)
        name = name.strip()
        return name if ok and name else None

    def _add_profile(self) -> None:
        name = self._ask_name("New profile", "New profile")
        if not name:
            return
        self.settings.profiles.append(Profile(self.settings.unique_name(name)))
        self._switch_profile(len(self.settings.profiles) - 1)

    def _copy_profile(self) -> None:
        source = self.settings.profile
        name = self._ask_name("Copy profile", f"{source.name} copy")
        if not name:
            return
        self.settings.profiles.append(source.copy(self.settings.unique_name(name)))
        self._switch_profile(len(self.settings.profiles) - 1)

    def _rename_profile(self) -> None:
        profile = self.settings.profile
        name = self._ask_name("Rename profile", profile.name)
        if not name or name == profile.name:
            return
        profile.name = self.settings.unique_name(name)
        self._refresh_profiles()
        self.settings.save()

    def _delete_profile(self) -> None:
        if len(self.settings.profiles) < 2:
            QMessageBox.information(
                self, "Profiles", "This is the only profile, so it cannot be deleted."
            )
            return
        profile = self.settings.profile
        answer = QMessageBox.question(
            self, "Delete profile",
            f'Delete profile "{profile.name}" along with its mappings ({len(profile.mappings)})?',
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.settings.profiles.pop(self.settings.active)
        self._switch_profile(min(self.settings.active, len(self.settings.profiles) - 1))

    # --- system tray --------------------------------------------------
    def _build_tray(self) -> None:
        """Notification-area icon: the program keeps running when the window is closed."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            self.chk_tray.setChecked(False)
            self.chk_tray.setEnabled(False)
            self._log("System tray is unavailable, so the window closes normally.")
            return

        self.tray = QSystemTrayIcon(app_icon(IDLE), self)
        self.tray.setToolTip("MidiKeys")

        menu = QMenu(self)
        self.act_show = QAction("Show window", self)
        self.act_show.triggered.connect(self.show_from_tray)
        menu.addAction(self.act_show)

        # Reverse synchronization happens in _update_controls: setChecked inside the handler
        # toggled() breaks nested signal ordering.
        self.act_arm = QAction("Translation", self)
        self.act_arm.setCheckable(True)
        self.act_arm.setChecked(self.btn_arm.isChecked())
        self.act_arm.triggered.connect(self.btn_arm.setChecked)
        menu.addAction(self.act_arm)

        self.menu_profiles = menu.addMenu("Profile")
        self._rebuild_profile_menu()

        act_panic = QAction("Panic (release all)", self)
        act_panic.triggered.connect(self._panic)
        menu.addAction(act_panic)

        menu.addSeparator()
        act_quit = QAction("Exit", self)
        act_quit.triggered.connect(self.quit_app)
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_from_tray()

    def show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self) -> None:
        if not self.tray:
            self.showMinimized()
            return
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.showMessage(
                "MidiKeys is running in the background",
                'The icon is in the notification area (the "^" button on the right side of the taskbar). '
                "Double-click opens the window; right-click opens the menu.",
                app_icon(ACTIVE if self.engine.armed else IDLE),
                6000,
            )

    def _apply_tray_setting(self, checked: bool) -> None:
        self.settings.minimize_to_tray = checked
        self.settings.save()

    def quit_app(self) -> None:
        """Actual quit, unlike closing the window to the tray."""
        self._quitting = True
        self.close()

    # --- devices ------------------------------------------------------
    def _refresh_devices(self) -> None:
        devices = engine.list_devices()
        current = self.combo_device.currentText()
        self.combo_device.clear()
        self.combo_device.addItems(devices)
        if current in devices:
            self.combo_device.setCurrentText(current)
        if not devices:
            self._log('No MIDI inputs found. Connect a device and click "Refresh".')

    def _connect(self) -> None:
        if self.engine.device:
            self.btn_arm.setChecked(False)
            self.engine.disconnect()
            self._update_controls()
            return
        name = self.combo_device.currentText()
        if not name:
            QMessageBox.warning(self, "No device", "No MIDI input selected.")
            return
        try:
            self.engine.connect(name)
        except Exception as exc:
            QMessageBox.critical(self, "Connection error", str(exc))
            return
        self.settings.device = name
        self._update_controls()

    def _update_controls(self) -> None:
        connected = bool(self.engine.device)
        self.btn_connect.setText("Disconnect" if connected else "Connect")
        self.combo_device.setEnabled(not connected)
        self.btn_refresh.setEnabled(not connected)
        self.lbl_device.setText(self.engine.device or "Not connected")
        self.btn_arm.setText(
            "Disable translation" if self.engine.armed else "Enable translation"
        )
        if getattr(self, "act_arm", None) is not None:
            self.act_arm.setChecked(self.engine.armed)

    # --- translation -----------------------------------------------------
    def _toggle_armed(self, checked: bool) -> None:
        if checked and not self.engine.device:
            QMessageBox.warning(self, "No device", "Connect a MIDI device first.")
            self.btn_arm.setChecked(False)
            return
        self.engine.armed = checked
        if not checked:
            self.engine.release_all()
        self._log("Translation enabled" if checked else "Translation disabled")
        self._update_controls()

    def _panic(self) -> None:
        self.engine.release_all()
        self._log("All keys released")

    def _apply_velocity(self, value: int) -> None:
        self.engine.min_velocity = value
        self.settings.min_velocity = value

    # --- table ---------------------------------------------------------
    def _refresh_table(self) -> None:
        row_before = self.table.currentRow()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.settings.mappings))
        for row, mapping in enumerate(self.settings.mappings):
            check = QTableWidgetItem()
            check.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            check.setCheckState(
                Qt.CheckState.Checked if mapping.enabled else Qt.CheckState.Unchecked
            )
            self.table.setItem(row, 0, check)
            for column, text in enumerate(
                (
                    mapping.trigger_text(),
                    format_combo(mapping.keys),
                    MODE_LABELS.get(mapping.mode, mapping.mode),
                    mapping.comment,
                ),
                start=1,
            ):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        if 0 <= row_before < self.table.rowCount():
            self.table.selectRow(row_before)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        mapping = self.settings.mappings[item.row()]
        mapping.enabled = item.checkState() == Qt.CheckState.Checked
        self.engine.set_mappings(self.settings.mappings)
        self.settings.save()

    def _current_mapping_index(self) -> int | None:
        row = self.table.currentRow()
        return row if 0 <= row < len(self.settings.mappings) else None

    def _add_mapping(self) -> None:
        dialog = MappingDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_mapping:
            self.settings.mappings.append(dialog.result_mapping)
            self._commit_mappings()

    def _edit_mapping(self) -> None:
        index = self._current_mapping_index()
        if index is None:
            return
        dialog = MappingDialog(self, self.settings.mappings[index])
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_mapping:
            self.settings.mappings[index] = dialog.result_mapping
            self._commit_mappings()

    def _delete_mapping(self) -> None:
        index = self._current_mapping_index()
        if index is None:
            return
        del self.settings.mappings[index]
        self._commit_mappings()

    def _commit_mappings(self) -> None:
        self.engine.set_mappings(self.settings.mappings)
        self._refresh_table()
        self.settings.save()

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import settings", "", "JSON (*.json);;All files (*)"
        )
        if not path:
            return
        loaded = Settings.load(Path(path))
        # Import adds profiles instead of overwriting existing ones.
        for profile in loaded.profiles:
            self.settings.profiles.append(
                Profile(self.settings.unique_name(profile.name), profile.mappings)
            )
        self._switch_profile(len(self.settings.profiles) - 1)
        self._log(
            "Imported profiles: "
            + ", ".join(f'"{p.name}"' for p in loaded.profiles)
        )

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export settings", "midikeys.json", "JSON (*.json)"
        )
        if not path:
            return
        self.settings.save(Path(path))
        self._log(f"Exported profiles: {len(self.settings.profiles)} -> {path}")

    # --- log and status --------------------------------------------------
    def _on_midi_event(self, text: str) -> None:
        if self.chk_monitor.isChecked():
            self._log(text)

    def _log(self, text: str) -> None:
        self.log.appendPlainText(text)

    def _update_status(self) -> None:
        held = self.keys.held_keys()
        if held:
            message = "Held: " + ", ".join(held)
        elif not self.engine.device:
            message = "Device is not connected"
        elif self.engine.armed:
            message = "Translation enabled - F12 releases all keys"
        else:
            message = "Connected, translation disabled"
        self.statusBar().showMessage(message)

        if not self.tray:
            return
        if not self.engine.device:
            state, accent = "offline", OFFLINE
        elif self.engine.armed:
            state, accent = "armed", ACTIVE
        else:
            state, accent = "idle", IDLE
        if state != self._tray_state:
            self._tray_state = state
            self.tray.setIcon(app_icon(accent))
            self.setWindowIcon(app_icon(accent))
        self.tray.setToolTip(f"MidiKeys - {self.settings.profile.name}\n{message}")

    # --- minimize and close -----------------------------------------
    def changeEvent(self, event) -> None:  # noqa: N802 (Qt style)
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self.tray
            and self.chk_tray.isChecked()
        ):
            # Do not hide the window directly in the handler; defer to the next event loop tick.
            QTimer.singleShot(0, self.hide_to_tray)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt style)
        if not self._quitting and self.tray and self.chk_tray.isChecked():
            event.ignore()
            self.hide_to_tray()
            return
        self.settings.autostart = self.engine.armed
        self.settings.min_velocity = self.engine.min_velocity
        self.settings.minimize_to_tray = self.chk_tray.isChecked()
        try:
            self.settings.save()
        except OSError as exc:
            QMessageBox.warning(self, "Failed to save", f"{config_path()}\n{exc}")
        self.engine.disconnect()
        self.keys.release_all()
        if self.tray:
            self.tray.hide()
        super().closeEvent(event)
        QApplication.quit()


class SingleInstance(QObject):
    """A second launch does not start another instance; it shows the first instance window."""

    activated = pyqtSignal()
    NAME = "midikeys-single-instance"

    def __init__(self) -> None:
        super().__init__()
        self.already_running = False
        self._server: QLocalServer | None = None

        probe = QLocalSocket()
        probe.connectToServer(self.NAME)
        if probe.waitForConnected(300):
            probe.write(b"show")
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
            self.already_running = True
            return

        QLocalServer.removeServer(self.NAME)  # clean up the socket after a crash
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(self.NAME)

    def _on_connection(self) -> None:
        # The connection itself is the request to show the window; no data needs to be read.
        connection = self._server.nextPendingConnection()
        if connection is None:
            return
        connection.disconnected.connect(connection.deleteLater)
        self.activated.emit()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("MidiKeys")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)  # the window can be closed while the program keeps running in the tray
    app.setWindowIcon(app_icon(IDLE))

    if "--devices" in sys.argv[1:]:
        # Diagnostics: whether the MIDI backend loaded in the bundled exe and what it sees.
        text = engine.diagnostics()
        if sys.stdout is not None:
            print(text)
        else:  # windowed builds have no console, so show a dialog
            QMessageBox.information(None, "MIDI inputs", text)
        return

    instance = SingleInstance()
    if instance.already_running:
        print("MidiKeys is already running; the existing instance window was opened.")
        return

    window = MainWindow()
    instance.activated.connect(window.show_from_tray)
    start_hidden = "--minimized" in sys.argv[1:] or window.settings.start_minimized
    if start_hidden and window.tray:
        window.hide_to_tray()
    else:
        window.show()
    sys.exit(app.exec())
