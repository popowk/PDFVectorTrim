from pathlib import Path
import unittest,sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ci'))
import latest,merge

class ReleasePolicy(unittest.TestCase):
    def test_only_current_exe_link_is_generated(self):
        notes=latest.release_notes('verified')
        url=f'https://github.com/{latest.REPO}/releases/download/v{latest.CURRENT}/{latest.EXE}'
        self.assertIn(f']({url})',notes)
        self.assertEqual(notes.count('/releases/download/'),1)
        self.assertNotIn('.zip',notes.lower())
        self.assertNotIn('SHA256SUMS.txt',notes)
        for template in ('## PDFVectorTrim 0.0.1 · Windows x64', latest.release_template()+' [old]('+url+'.zip)'):
            with patch.object(Path,'read_text',return_value=template):
                self.assertRaises(ValueError,latest.release_template)

    def test_cleanup_requires_explicit_mode_and_canonical_main(self):
        env={'GITHUB_REPOSITORY':latest.REPO,'GITHUB_REF':'refs/heads/main'}
        with patch.dict(latest.os.environ,env),patch.object(latest,'gh') as gh:
            for args in ([],['--unknown']):
                with patch.object(sys,'argv',['latest.py',*args]):
                    self.assertRaises(ValueError,latest.main)
            latest.os.environ['GITHUB_REF']='refs/heads/topic'
            for mode in ('--preflight','--verify-and-cleanup'):
                with patch.object(sys,'argv',['latest.py',mode]):
                    self.assertRaises(RuntimeError,latest.main)
            gh.assert_not_called()

    def test_require_exact_scan_pair(self):
        pair=('1'*64,'2'*64)
        with patch.dict(latest.os.environ, {'SCANNED_ZIP_SHA':pair[0],'SCANNED_EXE_SHA':pair[1]}):
            latest.check_scanned(pair)
            for changed in [(pair[0],'0'*64),('0'*64,pair[1]),pair[::-1]]:
                self.assertRaises(ValueError,latest.check_scanned,changed)
            del latest.os.environ['SCANNED_EXE_SHA']
            self.assertRaises(ValueError,latest.check_scanned,pair)

    def test_wrong_source_stops_release_review(self):
        with patch.object(latest,'verify') as verify:
            self.assertRaises(ValueError,latest.review_info,None,
                              {'target_commitish':'b'*40},'v1.0.6','a'*40)
            verify.assert_not_called()

    def test_numeric_latest_and_drafts(self):
        items=[dict(tag_name=t,draft=False) for t in ['v1.0.9','v1.0.10','v0.9.1','reference']]
        items.append(dict(tag_name='v1.1.0',draft=True))
        items.append(dict(tag_name='v0.8.0',draft=False,prerelease=True))
        self.assertEqual(latest.plan('v1.0.10',items),['v1.0.9','v0.9.1'])
    def test_no_cleanup_if_latest_is_stale(self):
        with self.assertRaises(ValueError):
            latest.plan('v1.0.0',[dict(tag_name='v1.0.1',draft=False)])
    def test_preserve_branch_if_new_commits_arrive(self):
        old='a'*40;new='b'*40
        with patch.dict(merge.os.environ,{'GITHUB_REPOSITORY':'popowk/PDFVectorTrim','TESTED_HEAD':old,
                       'TESTED_BASE':'c'*40,'BRANCH':'test/next'}),patch.object(merge,'git',return_value=new),patch.object(merge,'api') as api:
            merge.main()
            api.assert_not_called()
    def test_fresh_branch_stays_available(self):
        head='a'*40
        with patch.dict(merge.os.environ,{'GITHUB_REPOSITORY':'popowk/PDFVectorTrim','TESTED_HEAD':head,
                       'TESTED_BASE':head,'BRANCH':'test/fresh'}),patch.object(merge,'git',side_effect=['',head]),patch.object(merge,'api') as api:
            merge.main()
            api.assert_not_called()
    def test_draft_stays_open(self):
        head='a'*40;base='b'*40
        with patch.dict(merge.os.environ,{'GITHUB_REPOSITORY':'popowk/PDFVectorTrim','TESTED_HEAD':head,
                       'TESTED_BASE':base,'BRANCH':'test/draft'}),patch.object(merge,'git',side_effect=['',head,'1',base]),patch.object(merge,'api',return_value=[{'draft':True}]) as api:
            merge.main()
            self.assertEqual(api.call_count,1)
            self.assertEqual(api.call_args.args[0],'pulls')
if __name__=='__main__':unittest.main()
