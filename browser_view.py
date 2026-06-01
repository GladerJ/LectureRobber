from PyQt5.QtWebEngineWidgets import QWebEngineView
class EmbeddedBrowser(QWebEngineView):
    def __init__(self):
        super().__init__()
        self._popup_views = []
    def createWindow(self, _window_type):
        popup = QWebEngineView(self)
        self._popup_views.append(popup)
        popup.urlChanged.connect(lambda url, view=popup: self._redirect_popup(url, view))
        popup.destroyed.connect(lambda *_args: self._remove_popup(popup))
        return popup
    def _redirect_popup(self, url, popup):
        if url.isValid() and url.toString() != "about:blank":
            self.setUrl(url)
            popup.deleteLater()
    def _remove_popup(self, popup):
        if popup in self._popup_views:
            self._popup_views.remove(popup)
