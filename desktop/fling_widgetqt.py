# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Widgets in PyQt6-WebEngine (Linux): the same rules as in WebView2. The page's files come through
a scheme of our own, every other request passes `_Filter` and then the proxy of fling_widgetnet."""
from __future__ import annotations

import json
import os

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QTimer, QUrl, Qt
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineSettings,
                                   QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor, QWebEngineUrlRequestJob,
                                   QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PyQt6.QtWebEngineWidgets import QWebEngineView

import fling_widgets as W
from fling_widgetui import bridge_script

CALL = "flingport:"                   # window.prompt(CALL + text) carries a bridge call to Python
_scheme = ""


def setup(scheme: str, args: list[str]) -> None:
    """Before QApplication: the scheme and Chromium's switches."""
    global _scheme
    _scheme = scheme
    s = QWebEngineUrlScheme(scheme.encode())
    s.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    F = QWebEngineUrlScheme.Flag
    s.setFlags(F.SecureScheme | F.CorsEnabled | F.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(s)
    quoted = [f'"{a}"' if " " in a else a for a in args]
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(quoted)      # ours alone: none from outside


def home(module: str) -> str:
    return _scheme + "://" + W.origin(module)[len("https://"):]


class _Files(QWebEngineUrlSchemeHandler):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page

    def requestStarted(self, job):
        url = job.requestUrl()
        if not url.toString().startswith(home(self.page.record["module"]) + "/"):
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return
        status, _, headers, body = W.file_answer(
            self.page.record, self.page.folder, url.path(QUrl.ComponentFormattingOption.FullyEncoded),
            bytes(job.requestMethod()).decode(), home(self.page.record["module"]))
        if status != 200:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        job.setAdditionalResponseHeaders({QByteArray(k.encode()): QByteArray(v.encode()) for k, v in headers.items()
                                          if k != "Content-Type"})
        buf = QBuffer(job)                            # goes with the job
        buf.setData(body)
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        job.reply(headers["Content-Type"].encode(), buf)


class _Filter(QWebEngineUrlRequestInterceptor):
    def __init__(self, page, parent):
        super().__init__(parent)
        self.page = page

    def interceptRequest(self, info: QWebEngineUrlRequestInfo):
        url = bytes(info.requestUrl().toEncoded()).decode("latin-1")
        if url.startswith((home(self.page.record["module"]) + "/", "data:", "blob:")):
            return
        if not W.may_go_out(self.page.record, url):
            info.block(True)
            self.page.card.refused(url)


class _Page(QWebEnginePage):
    def __init__(self, profile, page, parent):
        super().__init__(profile, parent)
        self.p = page

    def acceptNavigationRequest(self, url, kind, main):
        return main and url.toString() == home(self.p.record["module"]) + "/index.html"

    def createWindow(self, kind):
        return None

    def javaScriptAlert(self, origin, msg):
        pass

    def javaScriptConfirm(self, origin, msg):
        return False

    def javaScriptPrompt(self, origin, msg, default):
        if msg.startswith(CALL) and origin.toString().rstrip("/") == home(self.p.record["module"]):
            text = msg[len(CALL):]
            QTimer.singleShot(0, lambda: self.p.card.message(text))
        return False, ""

    def javaScriptConsoleMessage(self, level, msg, line, source):
        pass

    def chooseFiles(self, mode, old, types):
        return []


class QtView(QWebEngineView):
    def __init__(self, engine, page):
        super().__init__()
        self.page_, self.gone = page, False
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setAcceptDrops(False)
        self.profile_ = prof = QWebEngineProfile(None)         # no name: off the record, its own storage
        self.files, self.filter = _Files(page, prof), _Filter(page, prof)
        prof.installUrlSchemeHandler(_scheme.encode(), self.files)
        prof.setUrlRequestInterceptor(self.filter)
        prof.downloadRequested.connect(lambda d: d.cancel())
        js = QWebEngineScript()
        js.setSourceCode("(()=>{const p=window.prompt.bind(window);" + bridge_script(
            "s=>{p(" + json.dumps(CALL) + "+s)}") + "})()")
        js.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        js.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        js.setRunsOnSubFrames(False)
        prof.scripts().insert(js)
        self.web = _Page(prof, page, None)
        A = QWebEngineSettings.WebAttribute
        for a, on in ((A.JavascriptCanOpenWindows, False), (A.JavascriptCanAccessClipboard, False),
                      (A.LocalContentCanAccessRemoteUrls, False), (A.LocalContentCanAccessFileUrls, False),
                      (A.PluginsEnabled, False), (A.PdfViewerEnabled, False), (A.FullScreenSupportEnabled, False),
                      (A.ScreenCaptureEnabled, False), (A.WebRTCPublicInterfacesOnly, True), (A.DnsPrefetchEnabled, False),
                      (A.ErrorPageEnabled, False), (A.NavigateOnDropEnabled, False), (A.HyperlinkAuditingEnabled, False),
                      (A.AllowRunningInsecureContent, False), (A.FocusOnNavigationEnabled, False)):
            self.web.settings().setAttribute(a, on)
        self.web.settings().setUnknownUrlSchemePolicy(
            QWebEngineSettings.UnknownUrlSchemePolicy.DisallowUnknownUrlSchemes)
        if hasattr(self.web, "permissionRequested"):           # Qt 6.8+
            self.web.permissionRequested.connect(lambda p: p.deny())
        else:
            self.web.featurePermissionRequested.connect(lambda o, f: self.web.setFeaturePermission(
                o, f, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser))
        self.web.setBackgroundColor(Qt.GlobalColor.transparent)
        self.web.loadFinished.connect(lambda ok: self.gone or page.card.loaded(ok))
        self.web.renderProcessTerminated.connect(
            lambda *a: QTimer.singleShot(0, lambda: self.gone or page.card.failed("crash")))
        self.web.urlChanged.connect(self._moved)
        self.setPage(self.web)

    def _moved(self, url):
        """about:blank is loaded without asking acceptNavigationRequest: such a widget is stopped."""
        if not self.gone and url.toString().split("#")[0] != home(self.page_.record["module"]) + "/index.html":
            QTimer.singleShot(0, lambda: self.gone or self.page_.card.failed("crash"))

    def start(self):
        self.web.load(QUrl(home(self.page_.record["module"]) + "/index.html"))

    def run(self, js, done=None):
        if self.gone:
            return
        if done is None:
            self.web.runJavaScript(js)
        else:
            self.web.runJavaScript(js, done)

    def take_keys(self):
        self.setFocus()

    def give_keys(self):
        self.window().setFocus()

    def has_keys(self) -> bool:
        return self.window().isActiveWindow()

    def stop(self):
        self.gone = True
        self.web.setParent(None)
        self.setPage(None)
        self.web.deleteLater()                                 # the page before its profile
        self.web.destroyed.connect(self.profile_.deleteLater)


def make_view(engine, page) -> QtView:
    return QtView(engine, page)
