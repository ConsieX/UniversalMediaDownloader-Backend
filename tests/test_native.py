#!/usr/bin/env python3
"""Offline integration test. The extractor is mocked; no external media is fetched."""
import json, os, pathlib, re, struct, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "native/host.py"
FAKE = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, time
a=sys.argv
url=a[-1]
if "fail" in url:
    print("ERROR: Requested format is not available",file=sys.stderr)
    sys.exit(1)
if "--dump-single-json" in a:
    print(json.dumps({"title":"Authorized test video","uploader":"Test Creator","duration":42,"thumbnail":"","formats":[{"height":1080,"vcodec":"avc1","ext":"mp4"},{"height":720,"vcodec":"avc1","ext":"mp4"},{"vcodec":"none","ext":"m4a"}]}))
    sys.exit(0)
assert "--no-playlist" in a and "--ignore-config" in a
fmt="mp3" if "-x" in a else a[a.index("--merge-output-format")+1]
folder=pathlib.Path(a[a.index("-P")+1]); name=a[a.index("-o")+1].replace("%(ext)s",fmt)
print("UMD_META\t"+json.dumps("Authorized test video")+"\t"+json.dumps("Test Creator"),flush=True)
print("UMD_PROGRESS\tdownloading\t50\t100\t100\t1\tvideo",flush=True)
time.sleep(.3)
print("UMD_PROGRESS\tfinished\t100\t100\tNA\t0\tvideo",flush=True)
print("UMD_PROCESS",flush=True)
time.sleep(.1)
f=folder/name
# Fixture bytes are deliberately not media; no external download is performed.
f.write_bytes(b"offline test output")
print("UMD_FILE\t"+json.dumps(str(f)),flush=True)
'''
class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.home=Path(self.tmp.name)
        self.bin=self.home/"bin"
        self.bin.mkdir()
        for name,content in (("yt-dlp",FAKE),("ffmpeg","#!/bin/sh\nexit 0\n"),("xdg-open","#!/bin/sh\nexit 0\n")):
            p=self.bin/name;p.write_text(content);p.chmod(0o755)
        self.env={**os.environ,"HOME":str(self.home),"XDG_STATE_HOME":str(self.home/"state"),"XDG_CONFIG_HOME":str(self.home/"config"),"PATH":str(self.bin)+":"+os.environ["PATH"]}
    def tearDown(self):
        self.tmp.cleanup()
    def call(self,**req):
        b=json.dumps(req).encode()
        proc=subprocess.run([sys.executable,str(HOST)],input=struct.pack("=I",len(b))+b,capture_output=True,env=self.env,timeout=5,check=True)
        length=struct.unpack("=I",proc.stdout[:4])[0]
        self.assertEqual(length,len(proc.stdout)-4)
        return json.loads(proc.stdout[4:])
    def wait(self,callback):
        for _ in range(80):
            x=callback()
            if x.get("status") in ("completed","failed"):
                return x
            time.sleep(.08)
        self.fail("Timed out waiting for worker")
    def test_full_workflow(self):
        ping=self.call(action="ping")
        self.assertTrue(ping["ready"])
        self.assertEqual(ping["version"],"0.2.0")
        self.assertEqual(ping["release"],"0.3.2")
        url="https://example.org/authorized-video"
        pr=self.call(action="inspect",url=url)["preview"]
        p=self.wait(lambda:self.call(action="preview",id=pr["id"])["preview"])
        self.assertEqual(p["status"],"completed")
        self.assertEqual(p["metadata"]["heights"],[1080,720])
        self.assertEqual(p["metadata"]["containers"],["M4A","MP4"])
        for fmt in ("mp4","mkv","mp3"):
            job=self.call(action="download",url=url,quality="1080",format=fmt,preview_id=pr["id"])["job"]
            self.assertEqual(job["title"],"Authorized test video")
            self.assertRegex(job["stem"],r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d{9}$")
            end=self.wait(lambda:next(j for j in self.call(action="list")["jobs"] if j["id"]==job["id"]))
            self.assertEqual(end["status"],"completed",end)
            self.assertEqual(end["percent"],100)
            self.assertTrue(Path(end["file"]).exists())
            self.assertEqual(Path(end["file"]).suffix,"."+fmt)
            self.assertTrue(self.call(action="open_file",id=job["id"])["ok"])
            self.assertTrue(self.call(action="open_log",id=job["id"])["ok"])
        self.assertTrue(self.call(action="clear_history")["ok"])
        self.assertEqual(self.call(action="list")["jobs"],[])
        self.assertEqual(len(list((self.home/"Downloads/UniversalMediaDownloader").glob("*"))),3)
    def test_errors(self):
        for url in ("file:///etc/passwd","http://127.0.0.1/x","https://user:pass@example.org/x","--version"):
            self.assertFalse(self.call(action="inspect",url=url)["ok"])
        self.assertFalse(self.call(action="download",url="https://example.org/x",quality="bad",format="mp4")["ok"])
        job=self.call(action="download",url="https://example.org/fail",quality="best",format="mp4")["job"]
        end=self.wait(lambda:next(j for j in self.call(action="list")["jobs"] if j["id"]==job["id"]))
        self.assertEqual(end["status"],"failed")
        self.assertIn("unavailable",end["error"])
    def test_installer(self):
        folder=HOST.parent.parent
        extid="a"*32
        subprocess.run(["bash",str(folder/"install.sh"),extid],env=self.env,check=True,capture_output=True)
        p=self.home/"config/google-chrome/NativeMessagingHosts/local.umd.json"
        m=json.loads(p.read_text())
        self.assertEqual(m["path"],str(HOST));self.assertEqual(m["allowed_origins"],["chrome-extension://"+extid+"/"])
        firefox=self.home/".mozilla/native-messaging-hosts/local.umd.json"
        gecko=json.loads(firefox.read_text())
        self.assertEqual(gecko["allowed_extensions"],["universal-media-downloader@umd.local"])
        self.assertEqual(gecko["path"],str(HOST))
        checked=subprocess.run([sys.executable,str(folder/"check.py")],env=self.env,check=True,capture_output=True,text=True)
        self.assertIn("Local ready.",checked.stdout)
        # An older Firefox registration for the same helper must be replaced, not retained.
        gecko["allowed_extensions"]=["legacy-extension@example.invalid"]
        firefox.write_text(json.dumps(gecko))
        subprocess.run(["bash",str(folder/"install.sh")],env=self.env,check=True,capture_output=True)
        self.assertEqual(json.loads(firefox.read_text())["allowed_extensions"],["universal-media-downloader@umd.local"])
        self.assertEqual(json.loads(p.read_text())["allowed_origins"],["chrome-extension://"+extid+"/"])
        # Adding Chrome with a different ID does not invalidate the Opera registration.
        subprocess.run(["bash",str(folder/"install.sh"),"b"*32],env=self.env,check=True,capture_output=True)
        self.assertEqual(json.loads(p.read_text())["allowed_origins"],["chrome-extension://"+extid+"/","chrome-extension://"+"b"*32+"/"])
        for profile in ("opera-gx","chromium","BraveSoftware/Brave-Browser","microsoft-edge","vivaldi"):
            self.assertTrue((self.home/"config"/profile/"NativeMessagingHosts/local.umd.json").exists())
        subprocess.run(["bash",str(folder/"uninstall.sh")],env=self.env,check=True,capture_output=True)
        self.assertFalse(p.exists())
        self.assertFalse(firefox.exists())
if __name__=="__main__":
    unittest.main(verbosity=2)
