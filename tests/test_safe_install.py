import os, pathlib, plistlib, subprocess, tempfile, unittest, importlib.util, shutil
from unittest import mock

ROOT=pathlib.Path(__file__).resolve().parents[1]
NAME="Morad's Persian-English Dictionary" if (ROOT/'export_apple.py').exists() else "Morad's Thesaurus"
IDENTITY='org.morads.dictionary.persian-english' if (ROOT/'export_apple.py').exists() else 'org.moby-thesaurus.macos'

def bundle(path, marker, identity=IDENTITY):
    p=path/'Contents'/'Resources';p.mkdir(parents=True)
    for f in ('Body.data','KeyText.index','KeyText.data','EntryID.index','EntryID.data'):(p/f).write_text(marker)
    (path/'Contents'/'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier':identity,'CFBundleName':NAME}))

class SafeInstall(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        self.home=self.root/'home';self.dest=self.home/'Library'/'Dictionaries'/(NAME+'.dictionary')
        bundle(self.dest,'old');self.new=self.root/'new'/(NAME+'.dictionary');bundle(self.new,'new')
        self.env=os.environ.copy();self.env.update(HOME=str(self.home),DICT_INSTALL_NO_OPEN='1')
    def tearDown(self): self.tmp.cleanup()
    def run_install(self):return subprocess.run(['/bin/bash',str(ROOT/'scripts/install-macos.sh'),str(self.new)],env=self.env,capture_output=True,text=True)
    def body(self):return (self.dest/'Contents'/'Resources'/'Body.data').read_text()
    def test_bad_identity_keeps_old_bundle(self):
        (self.new/'Contents'/'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier':'wrong'}))
        self.assertNotEqual(self.run_install().returncode,0);self.assertEqual(self.body(),'old')
    def test_symlink_resource_keeps_old_bundle(self):
        f=self.new/'Contents'/'Resources'/'Body.data';f.unlink();f.symlink_to(self.dest/'Contents'/'Resources'/'Body.data')
        self.assertNotEqual(self.run_install().returncode,0);self.assertEqual(self.body(),'old')
    def test_success_installs_new_and_retains_old(self):
        r=self.run_install();self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(self.body(),'new')
        backups=list(self.dest.parent.glob('.dictionary-backups/*/Contents/Resources/Body.data'))
        self.assertEqual(len(backups),1);self.assertEqual(backups[0].read_text(),'old')
    def test_same_destination_as_source_refuses_to_move_it(self):
        self.new=self.dest;self.assertNotEqual(self.run_install().returncode,0);self.assertEqual(self.body(),'old')
    def installer(self):
        spec=importlib.util.spec_from_file_location('install_dictionary',ROOT/'scripts/install_dictionary.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
    def test_failed_stage_never_moves_previous_bundle(self):
        m=self.installer()
        with mock.patch.object(pathlib.Path,'home',return_value=self.home), mock.patch.object(m.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'ditto')):
            with self.assertRaises(subprocess.CalledProcessError):m.install(self.new,NAME,IDENTITY)
        self.assertEqual(self.body(),'old')
    def test_source_change_after_copy_refuses_install(self):
        m=self.installer()
        def copy_then_change(args,**kw):
            shutil.copytree(args[-2],args[-1],dirs_exist_ok=True)
            (self.new/'Contents/Resources/Body.data').write_text('changed')
        with mock.patch.object(pathlib.Path,'home',return_value=self.home), mock.patch.object(m.subprocess,'run',side_effect=copy_then_change):
            with self.assertRaises(ValueError):m.install(self.new,NAME,IDENTITY)
        self.assertEqual(self.body(),'old')
    def test_new_destination_arrival_is_not_replaced(self):
        m=self.installer();self.dest.rename(self.root/'old-preserved')
        def copy_and_arrive(args,**kw):
            shutil.copytree(args[-2],args[-1],dirs_exist_ok=True);bundle(self.dest,'arrived')
        with mock.patch.object(pathlib.Path,'home',return_value=self.home), mock.patch.object(m.subprocess,'run',side_effect=copy_and_arrive):
            with self.assertRaises(OSError):m.install(self.new,NAME,IDENTITY)
        self.assertEqual(self.body(),'arrived')
if __name__=='__main__':unittest.main()
