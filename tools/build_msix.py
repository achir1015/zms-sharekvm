"""製作 Microsoft Store 格式（MSIX）。先執行 tools/build_windows.py --pack。

用法：python tools/build_msix.py                     測試版（未簽章，只能在自己的電腦試裝）
      python tools/build_msix.py --store             送審版，身分資料讀 packaging/store.json（合作夥伴中心 → 產品識別）
需要 Windows SDK 的 makeappx.exe、makepri.exe。
"""
import glob
import json
import os
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from km import APP_ID, APP_NAME, APP_VERSION, AUTHOR  # noqa: E402

# 未簽章的測試套件，發行者一定要帶這個識別碼，Windows 才肯安裝
TEST = dict(name="ZMS.ShareKVM.Test", publisher="CN=ZMS ShareKVM Test, OID.2.25.311729368913984317654407730594956997722=1",
            publisher_display=AUTHOR, display=APP_NAME + "（測試版）")
DESC = "多台電腦共用一組鍵盤、滑鼠與螢幕，跨裝置剪貼簿與傳檔"

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:desktop="http://schemas.microsoft.com/appx/manifest/desktop/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap desktop rescap">
  <Identity Name="{name}" Publisher="{publisher}" Version="{version}" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>{display}</DisplayName>
    <PublisherDisplayName>{publisher_display}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Resources>
    <Resource Language="zh-TW" />
  </Resources>
  <Applications>
    <Application Id="App" Executable="{exe}" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="{display}" Description="{desc}" BackgroundColor="transparent"
        Square150x150Logo="Assets\\Square150x150Logo.png" Square44x44Logo="Assets\\Square44x44Logo.png" />
      <Extensions>
        <desktop:Extension Category="windows.startupTask" Executable="{exe}" EntryPoint="Windows.FullTrustApplication">
          <desktop:StartupTask TaskId="ZMSShareKVM" Enabled="false" DisplayName="共用鍵盤滑鼠螢幕" />
        </desktop:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""


def sdk(name):
    found = glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\%s" % name)
    if not found:
        raise SystemExit("找不到 %s（Windows SDK）" % name)
    return max(found, key=lambda p: [int(x) for x in p.split(os.sep)[-3].split(".")])


def images(out):
    from PIL import Image
    os.makedirs(out)
    src = Image.open(os.path.join(HERE, "icons", "icon-512.png")).convert("RGBA")

    def save(name, size, pad=0.0):
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        n = round(size * (1 - pad))
        im.paste(src.resize((n, n), Image.LANCZOS), ((size - n) // 2,) * 2)
        im.save(os.path.join(out, name))
    for scale in (100, 200, 400):
        save("StoreLogo.scale-%d.png" % scale, 50 * scale // 100)
        save("Square44x44Logo.scale-%d.png" % scale, 44 * scale // 100)
        save("Square150x150Logo.scale-%d.png" % scale, 150 * scale // 100, 0.3)
    for n in (16, 24, 32, 48, 256):                         # 工作列、開始功能表：不要系統底色
        save("Square44x44Logo.targetsize-%d.png" % n, n)
        save("Square44x44Logo.targetsize-%d_altform-unplated.png" % n, n)


def main():
    store = "--store" in sys.argv
    ids = json.load(open(os.path.join(HERE, "packaging", "store.json"), encoding="utf-8")) if store else TEST
    major, minor, patch = APP_VERSION.split(".")
    version = "%d.%s.%s.0" % (int(major) + 1, minor, patch)    # Store 規定第一碼不能是 0、第四碼一定是 0
    exe = APP_ID + ".exe"
    dist = os.path.join(HERE, "dist", APP_ID)
    if not os.path.isfile(os.path.join(dist, exe)):
        raise SystemExit("請先執行 tools/build_windows.py --pack")
    root = os.path.join(HERE, "build", "msix")
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(dist, root)
    shutil.copytree(os.path.join(HERE, "packaging", "mariadb"), os.path.join(root, "mariadb"))
    images(os.path.join(root, "Assets"))
    vals = dict(ids, version=version, exe=exe, desc=DESC)
    with open(os.path.join(root, "AppxManifest.xml"), "w", encoding="utf-8") as f:
        f.write(MANIFEST.format(**{k: escape(v, {'"': "&quot;"}) for k, v in vals.items()}))
    cfg = os.path.join(HERE, "build", "priconfig.xml")
    subprocess.run([sdk("makepri.exe"), "createconfig", "/cf", cfg, "/dq", "zh-TW", "/pv", "10.0.0", "/o"], check=True, stdout=subprocess.DEVNULL)
    # 只登記圖示，不把整個程式資料夾的檔案都當成資源
    pri = os.path.join(HERE, "build", "msix-pri")
    shutil.rmtree(pri, ignore_errors=True)
    os.makedirs(pri)
    shutil.copytree(os.path.join(root, "Assets"), os.path.join(pri, "Assets"))
    subprocess.run([sdk("makepri.exe"), "new", "/pr", pri, "/cf", cfg, "/mn", os.path.join(root, "AppxManifest.xml"),
                    "/of", os.path.join(root, "resources.pri"), "/o"], check=True, stdout=subprocess.DEVNULL)
    out = os.path.join(HERE, "dist-installer", "%s-%s-%s.msix" % (APP_ID, version, "store" if store else "test"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run([sdk("makeappx.exe"), "pack", "/d", root, "/p", out, "/o"], check=True, stdout=subprocess.DEVNULL)
    print("完成：%s（%.1f MB）" % (out, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    main()
