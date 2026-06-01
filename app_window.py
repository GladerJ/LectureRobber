from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from automation import build_entry_detection_script, build_fill_script
from browser_view import EmbeddedBrowser
from config_store import DEFAULT_CONFIG_PATH, load_config, save_config
class BrowserWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LectureRobber")
        self.resize(1440, 880)
        self._pending_keyword = ""
        self._pending_fill_rules = []
        self._pending_radio_values = []
        self._reset_execution_state(active=False)
        self.browser = EmbeddedBrowser()
        self.browser.urlChanged.connect(self._sync_current_url)
        self.browser.loadStarted.connect(self._on_load_started)
        self.browser.loadFinished.connect(self._on_load_finished)
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_browser_panel())
        splitter.addWidget(self._build_control_panel())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([1030, 410])
        root = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(splitter, 1)
        root.setLayout(layout)
        self.setCentralWidget(root)
        self.browser.setUrl(QUrl("about:blank"))
    def _reset_execution_state(self, active):
        self._execution_active = active
        self._execution_phase = "idle"
        self._fill_started = False
        self._entry_detect_attempt = 0
        self._entry_detection_scheduled = False
        self._waiting_after_entry_click = False
        self._post_click_load_started = False
    def _build_browser_panel(self):
        self.back_button = self._tool_button("<", "后退", self.browser.back)
        self.forward_button = self._tool_button(">", "前进", self.browser.forward)
        self.reload_button = self._tool_button("R", "刷新", self.browser.reload)
        self.current_url_bar = QLineEdit()
        self.current_url_bar.setReadOnly(True)
        self.current_url_bar.setPlaceholderText("当前网页地址")
        self.status_label = QLabel("")
        self.status_label.setFixedWidth(72)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(8, 8, 8, 4)
        toolbar.setSpacing(6)
        for widget in (self.back_button, self.forward_button, self.reload_button):
            toolbar.addWidget(widget)
        toolbar.addWidget(self.current_url_bar, 1)
        toolbar.addWidget(self.status_label)
        panel = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(toolbar)
        layout.addWidget(self.browser, 1)
        panel.setLayout(layout)
        return panel
    def _build_control_panel(self):
        title = QLabel("执行配置")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.url_input = QLineEdit()
        self.entry_keyword_input = QLineEdit("开始作答")
        self.entry_keyword_input.setPlaceholderText("例如：开始作答")
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("URL", self.url_input)
        form.addRow("进入按钮词", self.entry_keyword_input)
        config_buttons = self._button_row(
            ("保存配置", self.save_default_config),
            ("导入配置", self.import_config),
            ("导出配置", self.export_config),
        )
        self.rules_table = self._table(["Key", "Value"], max_height=None)
        rule_buttons = self._button_row(("新增", lambda: self._add_table_row(self.rules_table, 2)), ("删除", self._delete_selected_rules))
        self.radio_values_table = self._table(["Value"], max_height=150)
        radio_buttons = self._button_row(("新增单选", lambda: self._add_table_row(self.radio_values_table, 1)), ("删除单选", self._delete_selected_radio_values))
        self.execute_button = QPushButton("立即执行")
        self.execute_button.clicked.connect(self.execute)
        self.execute_button.setMinimumHeight(34)
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setPlaceholderText("执行日志会显示在这里")
        self.console.setMinimumHeight(180)
        panel = QWidget()
        panel.setMinimumWidth(360)
        panel.setMaximumWidth(520)
        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addLayout(form)
        layout.addLayout(config_buttons)
        layout.addWidget(self._section_label("填空 Key / Value"))
        layout.addWidget(self.rules_table, 1)
        layout.addLayout(rule_buttons)
        layout.addWidget(self._section_label("单选 Value"))
        layout.addWidget(self.radio_values_table)
        layout.addLayout(radio_buttons)
        layout.addWidget(self.execute_button)
        layout.addWidget(self._section_label("控制台"))
        layout.addWidget(self.console, 1)
        panel.setLayout(layout)
        self._add_table_row(self.rules_table, 2)
        self._add_table_row(self.radio_values_table, 1)
        self._load_default_config_if_available()
        return panel
    def _tool_button(self, text, tooltip, handler):
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tooltip)
        button.clicked.connect(handler)
        return button
    def _button_row(self, *items):
        row = QHBoxLayout()
        row.setSpacing(6)
        for text, handler in items:
            button = QPushButton(text)
            button.clicked.connect(handler)
            row.addWidget(button)
        return row
    def _section_label(self, text):
        label = QLabel(text)
        label.setStyleSheet("font-weight: 600;")
        return label
    def _table(self, headers, max_height):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed)
        for index in range(len(headers)):
            mode = QHeaderView.Stretch if index == len(headers) - 1 else QHeaderView.ResizeToContents
            table.horizontalHeader().setSectionResizeMode(index, mode)
        if max_height:
            table.setMaximumHeight(max_height)
        return table
    def _add_table_row(self, table, columns, values=None):
        row = table.rowCount()
        table.insertRow(row)
        values = values or []
        for column in range(columns):
            value = values[column] if column < len(values) else ""
            table.setItem(row, column, QTableWidgetItem(str(value)))
    def _delete_selected_rules(self, *_args):
        self._delete_selected_rows(self.rules_table, lambda: self._add_table_row(self.rules_table, 2))
    def _delete_selected_radio_values(self, *_args):
        self._delete_selected_rows(self.radio_values_table, lambda: self._add_table_row(self.radio_values_table, 1))
    def _delete_selected_rows(self, table, ensure_row):
        rows = sorted({index.row() for index in table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        for row in rows:
            table.removeRow(row)
        if table.rowCount() == 0:
            ensure_row()
    def current_config(self):
        fill_rules, _partial_rows = self._fill_rules()
        return {"url": self.url_input.text().strip(), "entry_keyword": self.entry_keyword_input.text().strip(), "fill_rules": fill_rules, "radio_values": self._radio_values()}
    def apply_config(self, config):
        self.url_input.setText(str(config.get("url") or ""))
        self.entry_keyword_input.setText(str(config.get("entry_keyword") or "开始作答"))
        self._set_fill_rules(config.get("fill_rules") or config.get("rules") or [])
        self._set_radio_values(config.get("radio_values") or [])
    def save_default_config(self, *_args):
        try:
            save_config(DEFAULT_CONFIG_PATH, self.current_config())
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", f"配置保存失败：{exc}")
            return
        self._log(f"配置已保存: {DEFAULT_CONFIG_PATH}")
    def import_config(self, *_args):
        path, _filter = QFileDialog.getOpenFileName(self, "导入配置", str(DEFAULT_CONFIG_PATH.parent), "JSON 配置 (*.json);;所有文件 (*)")
        if not path:
            return
        try:
            self.apply_config(load_config(path))
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", f"配置导入失败：{exc}")
            return
        self._log(f"配置已导入: {path}")
    def export_config(self, *_args):
        path, _filter = QFileDialog.getSaveFileName(self, "导出配置", str(DEFAULT_CONFIG_PATH), "JSON 配置 (*.json);;所有文件 (*)")
        if not path:
            return
        path = self._json_path(path)
        try:
            save_config(path, self.current_config())
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", f"配置导出失败：{exc}")
            return
        self._log(f"配置已导出: {path}")
    def _json_path(self, path):
        filename = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        return path if "." in filename else f"{path}.json"
    def _load_default_config_if_available(self):
        if not DEFAULT_CONFIG_PATH.exists():
            return
        try:
            self.apply_config(load_config(DEFAULT_CONFIG_PATH))
        except Exception as exc:
            self._log(f"默认配置读取失败: {exc}")
    def _set_fill_rules(self, rules):
        self._set_table_values(self.rules_table, 2, ([rule.get("key") or "", rule.get("value") or ""] for rule in rules if isinstance(rule, dict)))
    def _set_radio_values(self, values):
        self._set_table_values(self.radio_values_table, 1, ([value] for value in values if str(value or "")))
    def _set_table_values(self, table, columns, rows):
        table.setRowCount(0)
        for values in rows:
            if any(str(value or "") for value in values):
                self._add_table_row(table, columns, values)
        if table.rowCount() == 0:
            self._add_table_row(table, columns)
    def execute(self, *_args):
        config = self._collect_config()
        if not config:
            return
        url, keyword, fill_rules, radio_values = config
        self._reset_execution_state(active=True)
        self._execution_phase = "detect"
        self._pending_keyword = keyword
        self._pending_fill_rules = fill_rules
        self._pending_radio_values = radio_values
        self.console.clear()
        self._log("开始执行")
        self._log(f"检测 URL: {url.toString()}")
        self._log(f"进入按钮关键词: {keyword}")
        self._log(f"填空规则数量: {len(fill_rules)}")
        self._log(f"单选 Value 数量: {len(radio_values)}")
        self.status_label.setText("执行中")
        if self.browser.url().toString() == url.toString():
            self._log("当前已经在目标 URL，刷新页面后继续")
            self.browser.reload()
        else:
            self._log("正在打开目标页面")
            self.browser.setUrl(url)
    def _collect_config(self):
        raw_url = self.url_input.text().strip()
        keyword = self.entry_keyword_input.text().strip()
        fill_rules, partial_rows = self._fill_rules()
        radio_values = self._radio_values()
        if not raw_url:
            QMessageBox.warning(self, "缺少 URL", "请先填写 URL。")
            return None
        url = self._build_url(raw_url)
        if not url.isValid():
            QMessageBox.warning(self, "URL 无效", "请输入有效的网址。")
            return None
        if not keyword:
            QMessageBox.warning(self, "缺少进入按钮词", "请填写进入按钮关键词，例如“开始作答”。")
            return None
        if partial_rows:
            QMessageBox.warning(self, "填空规则未完成", "Key 和 Value 必须同时填写；请补全或删除空缺行。")
            return None
        if not fill_rules and not radio_values:
            QMessageBox.warning(self, "缺少规则", "请至少填写一组填空 Key / Value，或一条单选 Value。")
            return None
        return url, keyword, fill_rules, radio_values
    def _fill_rules(self):
        rules = []
        partial_rows = []
        for row in range(self.rules_table.rowCount()):
            key = self._table_text(self.rules_table, row, 0)
            value = self._table_text(self.rules_table, row, 1)
            if not key and not value:
                continue
            if not key or not value:
                partial_rows.append(row)
                continue
            rules.append({"key": key, "value": value})
        return rules, partial_rows
    def _radio_values(self):
        return [self._table_text(self.radio_values_table, row, 0) for row in range(self.radio_values_table.rowCount()) if self._table_text(self.radio_values_table, row, 0)]
    def _table_text(self, table, row, column):
        item = table.item(row, column)
        return item.text().strip() if item else ""
    def _sync_current_url(self, url):
        self.current_url_bar.setText(url.toString())
    def _on_load_started(self):
        self.status_label.setText("加载中")
        if self._execution_active:
            self._log("页面开始加载")
            if self._waiting_after_entry_click:
                self._post_click_load_started = True
    def _on_load_finished(self, ok):
        self.status_label.setText("完成" if ok else "失败")
        if not self._execution_active:
            return
        current_url = self.browser.url().toString()
        if not ok:
            self._log(f"页面加载失败: {current_url}")
            self._execution_active = False
            return
        self._log(f"页面加载完成: {current_url}")
        if self._execution_phase == "detect":
            self._schedule_entry_detection()
        elif self._execution_phase == "fill":
            self._fill_forms("进入页面加载完成")
    def _schedule_entry_detection(self, delay_ms=300):
        if self._entry_detection_scheduled:
            return
        self._entry_detection_scheduled = True
        QTimer.singleShot(delay_ms, self._detect_entry_button)
    def _detect_entry_button(self):
        if not self._execution_active or self._execution_phase != "detect":
            return
        self._entry_detection_scheduled = False
        self._entry_detect_attempt += 1
        self._log(f"开始检测是否存在进入按钮，第 {self._entry_detect_attempt} 次")
        script = build_entry_detection_script(self._pending_keyword)
        self.browser.page().runJavaScript(script, self._on_entry_button_result)
    def _on_entry_button_result(self, result):
        if not self._execution_active or not isinstance(result, dict):
            return
        if result.get("clicked"):
            self._handle_entry_click(result)
            return
        if self._entry_detect_attempt < 6:
            self._log(f"暂未检测到进入按钮关键词: {self._pending_keyword}，继续等待页面渲染")
            self._schedule_entry_detection(delay_ms=500)
            return
        self._log(f"未检测到进入按钮关键词: {self._pending_keyword}")
        self._log("直接开始填写当前页面")
        self._execution_phase = "fill"
        self._fill_forms("未检测到进入按钮")
    def _handle_entry_click(self, result):
        text = result.get("text") or self._pending_keyword
        tag = result.get("tag", "")
        class_name = result.get("className", "")
        detail = f"{tag}.{class_name}" if class_name else tag
        self._log(f"检测到进入按钮: {text}")
        if detail:
            self._log(f"点击目标元素: {detail}")
        self._log("已模拟点击进入按钮，等待页面进入后填写")
        self._execution_phase = "fill"
        self._waiting_after_entry_click = True
        self._post_click_load_started = False
        QTimer.singleShot(1200, self._fill_after_entry_click_if_needed)
    def _fill_after_entry_click_if_needed(self):
        if not self._execution_active or self._execution_phase != "fill" or self._fill_started:
            return
        if self._post_click_load_started:
            self._log("点击后检测到页面跳转，等待新页面加载完成")
            return
        self._fill_forms("点击后未触发完整刷新，尝试直接填写")
    def _fill_forms(self, reason):
        if not self._execution_active or self._fill_started:
            return
        self._fill_started = True
        self._log(f"开始填写: {reason}")
        script = build_fill_script(self._pending_fill_rules, self._pending_radio_values)
        self.browser.page().runJavaScript(script, self._on_fill_result)
    def _on_fill_result(self, result):
        if not self._execution_active or not isinstance(result, dict):
            return
        matched = result.get("matched", 0)
        filled = result.get("filled", 0)
        self._log(f"检测到可填写文本控件: {result.get('controls', 0)} 个")
        self._log_fill_items(result.get("items", []), matched)
        radio = result.get("radio") or {}
        self._log_radio_items(radio)
        agreement = result.get("agreement") or {}
        self._log_agreement_items(agreement)
        self._log(f"完成，填空匹配 {matched} 项，新填写 {filled} 项，单选匹配 {radio.get('matched', 0)} 项，新选择 {radio.get('selected', 0)} 项，已选 {radio.get('already', 0)} 项，协议勾选 {agreement.get('checked', 0)} 项，已勾选 {agreement.get('already', 0)} 项")
        self.status_label.setText("完成")
        self._reset_execution_state(active=False)
    def _log_fill_items(self, items, matched):
        for item in items:
            key = item.get("key", "")
            status = item.get("status", "")
            context = item.get("context", "")
            message = f"检测到包含 Key「{key}」的表单项，已填写。上下文: {context}" if status == "filled" else f"检测到包含 Key「{key}」的表单项，内容已是目标值。上下文: {context}"
            self._log(message)
        if matched == 0:
            self._log("未匹配到任何 Key 对应的填空项")
    def _log_radio_items(self, radio):
        if radio.get("matched", 0) == 0:
            self._log("未匹配到任何单选 Value")
            return
        for item in radio.get("items", []):
            value = item.get("value", "")
            status = item.get("status", "")
            option = item.get("option", "")
            if status == "missing_option":
                self._log(f"未找到包含 Value「{value}」的单选选项")
            elif status == "already":
                self._log(f"包含 Value「{value}」的单选选项已选中。选项: {option}")
            else:
                self._log(f"已选择第一个包含 Value「{value}」的单选选项。选项: {option}")
    def _log_agreement_items(self, agreement):
        if agreement.get("found", 0) == 0:
            self._log("未检测到需要自动勾选的协议项")
            return
        for item in agreement.get("items", []):
            context = item.get("context", "")
            status = item.get("status", "")
            message = f"检测到协议勾选项，已处于勾选状态。上下文: {context}" if status == "already" else f"检测到协议勾选项，已自动勾选。上下文: {context}"
            self._log(message)
    def _log(self, message):
        self.console.appendPlainText(message)
        self.console.verticalScrollBar().setValue(self.console.verticalScrollBar().maximum())
    @staticmethod
    def _build_url(raw_url):
        lower_url = raw_url.lower()
        has_scheme = "://" in raw_url or lower_url.startswith(("about:", "file:"))
        if not has_scheme:
            raw_url = f"http://{raw_url}" if lower_url.startswith(("localhost", "127.0.0.1", "[::1]")) else f"https://{raw_url}"
        return QUrl.fromUserInput(raw_url)
