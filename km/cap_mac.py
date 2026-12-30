"""螢幕擷取（macOS，ScreenCaptureKit）：介面與 cap_win.py 相同。畫面有變才會收到新的一張，靜止時幾乎不耗電。

需要「系統設定 → 隱私權與安全性 → 螢幕與系統錄音」的權限（第一次開啟後要重新啟動本程式）。
"""
import io
import threading

import objc
import Quartz as Q
import ScreenCaptureKit as SC
from CoreMedia import CMSampleBufferGetImageBuffer, CMTimeMake
from Foundation import NSObject

from .macutil import preload

preload(Q)
preload(SC)
BGRA = 0x42475241


def allowed():
    return bool(Q.CGPreflightScreenCaptureAccess())


class KMFrames(NSObject):
    def stream_didOutputSampleBuffer_ofType_(self, stream, buf, typ):
        try:
            pb = CMSampleBufferGetImageBuffer(buf)
            if pb is not None and typ == 0:
                self.owner.frame(pb)
        except Exception as e:
            print("capture frame:", e, flush=True)

    def stream_didStopWithError_(self, stream, err):
        print("capture stopped:", err, flush=True)
        self.owner.stop()


def _wait(start, secs=8):
    """把「完成後呼叫」的系統功能變成等待結果。"""
    ev, box = threading.Event(), []

    def done(*a):                                                # 不可以有回傳值，否則系統當成例外，整個程式會當掉
        box.extend(a)
        ev.set()
    start(done)
    if not ev.wait(secs):
        raise RuntimeError("擷取螢幕沒有回應")
    return box


class Capture:
    def __init__(self, send, screen, fps=20, quality=70, max_w=1920):
        self.send, self.s, self.fps, self.quality, self.max_w = send, screen, fps, quality, max_w
        self.stop_ev = threading.Event()
        self.ack = threading.Semaphore(2)
        self.new = threading.Event()
        self.lock = threading.Lock()
        self.latest = None
        threading.Thread(target=self._run, daemon=True, name="capture").start()

    def acked(self):
        self.ack.release()

    def stop(self):
        self.stop_ev.set()
        self.ack.release()
        self.new.set()

    def frame(self, pb):
        """系統的影格只能短暫持有 → 立刻複製出來；來不及送的舊影格直接被新的取代。"""
        Q.CVPixelBufferLockBaseAddress(pb, 1)
        try:
            w, h, n = Q.CVPixelBufferGetWidth(pb), Q.CVPixelBufferGetHeight(pb), Q.CVPixelBufferGetBytesPerRow(pb)
            raw = bytes(Q.CVPixelBufferGetBaseAddress(pb).as_buffer(n * h))
        finally:
            Q.CVPixelBufferUnlockBaseAddress(pb, 1)
        with self.lock:
            self.latest = (w, h, n, raw)
        self.new.set()

    def _start(self):
        content, err = _wait(lambda cb: SC.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(False, True, cb))
        if content is None:
            raise RuntimeError(str(err))
        ds = content.displays()
        d = next((x for x in ds if int(x.displayID()) == self.s.get("id")), ds[0])
        cfg = SC.SCStreamConfiguration.alloc().init()
        w = min(self.max_w, int(self.s["w"] * (self.s.get("px") or 1)))
        cfg.setWidth_(w)
        cfg.setHeight_(int(round(w * self.s["h"] / self.s["w"] / 2)) * 2)
        cfg.setMinimumFrameInterval_(CMTimeMake(1, int(self.fps)))
        cfg.setPixelFormat_(BGRA)
        cfg.setColorSpaceName_(Q.kCGColorSpaceSRGB)
        cfg.setShowsCursor_(True)
        cfg.setQueueDepth_(4)
        self.out = KMFrames.alloc().init()
        self.out.owner = self
        st = SC.SCStream.alloc().initWithFilter_configuration_delegate_(SC.SCContentFilter.alloc().initWithDisplay_excludingWindows_(d, []), cfg, self.out)
        ok, err = st.addStreamOutput_type_sampleHandlerQueue_error_(self.out, 0, None, None)
        if not ok:
            raise RuntimeError(str(err))
        err = _wait(st.startCaptureWithCompletionHandler_)[0]
        if err is not None:
            raise RuntimeError(str(err))
        return st

    def _run(self):
        from PIL import Image
        st = None
        try:
            with objc.autorelease_pool():
                st = self._start()
            jpg = b""
            while not self.stop_ev.is_set():
                fresh = self.new.wait(1)                         # 靜止畫面每秒補送一張，後來才加入的人才看得到
                if not self.ack.acquire(timeout=2):
                    continue
                if self.stop_ev.is_set():
                    break
                self.new.clear()
                with self.lock:
                    f, self.latest = self.latest, None
                if f:
                    w, h, n, raw = f
                    o = io.BytesIO()
                    Image.frombuffer("RGB", (w, h), raw, "raw", "BGRX", n, 1).save(o, "JPEG", quality=self.quality)
                    jpg = o.getvalue()
                elif fresh or not jpg:
                    self.ack.release()
                    continue
                if not self.send(b"S" + jpg):
                    break
        except Exception as e:
            print("capture:", e, flush=True)
        finally:
            self.stop_ev.set()
            if st is not None:
                st.stopCaptureWithCompletionHandler_(lambda e: None)
