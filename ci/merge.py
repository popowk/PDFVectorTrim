"""Merge only a tested same-repository head into the base used for its tests."""
import json
import os
import subprocess
import re

def run(*args):
    return subprocess.check_output(args,text=True,encoding='utf-8').strip()

def git(*args):
    return run('git',*args)

def api(path,*args):
    result=run('gh','api','repos/popowk/PDFVectorTrim/'+path,*args)
    return json.loads(result) if result else None

def check(ok,msg):
    if not ok:raise RuntimeError(msg)

def main():
    repo='popowk/PDFVectorTrim'
    check(os.environ['GITHUB_REPOSITORY']==repo,'Unexpected repository')
    name=os.environ['BRANCH']
    ref='refs/heads/'+name
    if name=='main' or name.startswith(('dependabot/','renovate/')):return
    git('check-ref-format',ref)
    head=os.environ['TESTED_HEAD'];base=os.environ['TESTED_BASE']
    check(all(re.fullmatch('[0-9a-f]{40}',v) for v in [head,base]),'Invalid revision')
    def tip(refname):
        out=git('ls-remote','--refs','origin',refname)
        return out.split()[0] if out else None
    if tip(ref)!=head:
        print('Superseded branch head, no changes')
        return
    if head==base or git('rev-list','--count',base+'..'+head)=='0':
        print('No new commits on this branch. Nothing to merge or delete.')
        return
    if tip('refs/heads/main')!=base:
        print('Main advanced. Recheck this branch against the new base.')
        api('actions/workflows/integrate.yml/dispatches','-X','POST','-f','ref='+name)
        return
    pulls=api('pulls','-X','GET','-f','state=open','-f','head=popowk:'+name)
    if pulls:
        if len(pulls)!=1 or pulls[0]['draft'] or pulls[0]['base']['ref']!='main':
            print('Draft or non-main pull request, leaving branch in place')
            return
        pr=pulls[0]
        check(pr['head']['repo']['full_name']==repo and pr['head']['sha']==head,'Pull request changed')
        reviews=api('pulls/'+str(pr['number'])+'/reviews?per_page=100')
        decisions={}
        for review in reviews:
            if review['state'] in ('APPROVED','CHANGES_REQUESTED','DISMISSED'):
                decisions[review['user']['login']]=review['state']
        if 'CHANGES_REQUESTED' in decisions.values():
            print('Changes requested by reviewer, leaving branch in place')
            return
        merged=api('pulls/'+str(pr['number'])+'/merge','-X','PUT','-f','sha='+head,'-f','merge_method=merge')
        check(merged.get('merged'),'GitHub blocked the merge')
    elif os.environ.get('GITHUB_EVENT_NAME')=='pull_request':
        print('Pull request no longer open')
        return
    else:
        api('merges','-X','POST','-f','base=main','-f','head='+head,'-f','commit_message=Merge tested branch '+name)
    git('fetch','--no-tags','origin','main')
    git('merge-base','--is-ancestor',head,'FETCH_HEAD')
    print('Verified merge of',head,'into main')
    if git('diff','--name-only',base,'FETCH_HEAD','--','VERSION'):
        # Pushes made by GITHUB_TOKEN do not start another push workflow.
        api('actions/workflows/windows.yml/dispatches','-X','POST','-f','ref=main')
    if tip(ref)==head:
        # A fresh commit arriving since the tests must never be removed.
        git('push','--force-with-lease='+ref+':'+head,'origin',':'+ref)
        print('Removed merged branch',name)

if __name__=='__main__':main()
