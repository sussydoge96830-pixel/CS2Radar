"""Stable launcher support. Public GitHub only. No access to trading credentials."""
import os,sys,json,time,subprocess,re,hashlib,threading,shutil,ast
from pathlib import Path
from urllib import request,parse,error
home=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'CS2Radar'
app=home/'Desktop4'
prefs=app/'preferences.json'
initial='4.1.0'
def atomic(p,b):
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_bytes(b);tmp.replace(p)
def save(p,data):atomic(p,json.dumps(data).encode())
def read(p,default=None):
    try:return json.loads(p.read_bytes())
    except (OSError,ValueError):return default
def options():return dict({'repo':'','id':0,'monitor':True},**read(prefs,{}))
def ver(s):
    if not re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}',s):raise ValueError('版本格式錯誤')
    return tuple(map(int,s.split('.')))
def repo(s):
    s=s.strip().removeprefix('https://github.com/').rstrip('/').removesuffix('.git')
    if not re.fullmatch(r'[a-zA-Z0-9-]+/[a-zA-Z0-9_][a-zA-Z0-9_.-]*',s):raise ValueError('請填公開 GitHub 儲存庫網址')
    return s
def api(s):return 'https://api.github.com/repos/'+repo(s)
def host(url):
    u=parse.urlsplit(url)
    if u.scheme!='https' or u.netloc not in {'api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}:raise ValueError('不允許的下載來源')
class SafeRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        host(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def get(url):
    host(url)
    req=request.Request(url,headers={'User-Agent':'CS2Radar-Updater/4'})
    with request.build_opener(SafeRedirect).open(req,timeout=12) as h:
        b=h.read(2000001)
    if len(b)>2000000:raise ValueError('超過更新大小限制')
    return b
def identity(name):
    meta=json.loads(get(api(name)))
    if meta['full_name'].lower()!=repo(name).lower() or meta.get('private') or type(meta['id'])!=int:raise ValueError('儲存庫身分不符')
    return meta['id']
def verified(b,v,digest):
    if 'sha256:'+hashlib.sha256(b).hexdigest()!=digest:raise ValueError('SHA-256 不符')
    tree=ast.parse(b.decode('utf-8'))
    if not any(isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='APP_VERSION' and isinstance(n.value,ast.Constant) and n.value.value==v for n in tree.body):raise ValueError('程式版本不符')
    compile(tree,'radar.py','exec')
def check(config,current):
    name=config['repo']
    if not name:return None
    if identity(name)!=config['id']:raise ValueError('儲存庫已變更，停止更新')
    entry=json.loads(get(api(name)+'/releases/latest'))
    tag=entry['tag_name'];v=tag.removeprefix('v')
    if ver(v)<=ver(current):return None
    if entry.get('immutable') is not True or entry.get('draft') or entry.get('prerelease'):raise ValueError('只接受不可變更的正式版本')
    if read(app/'failed.json')==v:raise ValueError('此版本上次啟動失敗，已留在舊版')
    asset=next((a for a in entry['assets'] if a['name']=='radar.py'),None)
    if not asset or not asset.get('digest'):raise ValueError('缺少 radar.py 或雜湊')
    url='https://github.com/'+name+'/releases/download/'+tag+'/radar.py'
    if asset['browser_download_url'].lower()!=url.lower():raise ValueError('下載網址不符')
    b=get(asset['browser_download_url'])
    verified(b,v,asset['digest'])
    if identity(name)!=config['id']:raise ValueError('儲存庫 ID 已改變')
    atomic(app/('radar-'+v+'.py'),b)
    return {'v':v,'digest':asset['digest'],'id':config['id']}
def ps(script,env=None):
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    return subprocess.Popen([str(exe),'-NoProfile','-NonInteractive','-STA','-Command',script],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=dict(os.environ,**(env or {})),creationflags=subprocess.CREATE_NO_WINDOW)
def shortcut(which,enabled=True):
    assert which in ('Desktop','Startup')
    script="""$ErrorActionPreference='Stop'
$w=New-Object -ComObject WScript.Shell
$p=Join-Path ($w.SpecialFolders.Item($env:RADDEST)) ($env:RADLABEL+'.lnk')
if ($env:RADON -eq '0') {if(Test-Path -LiteralPath $p){Remove-Item -LiteralPath $p}; exit 0}
$s=$w.CreateShortcut($p)
$s.TargetPath=$env:RADEXE
$s.Arguments=$env:RADARGS
$s.WorkingDirectory=$env:RADDIR
$s.Save()
"""
    p=ps(script,dict(RADDEST=which,RADLABEL='慧嫝交易雷達',RADON=str(int(enabled)),RADEXE=str(Path(sys.executable).with_name('pythonw.exe')),RADARGS='"'+str(app/'launcher.py')+'"'+(' --tray' if which=='Startup' else ''),RADDIR=str(app)))
    if p.wait(timeout=15):raise OSError('無法設定捷徑')
def tray(callback):
    script="""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$owner=Get-Process -Id ([int]$env:RADPID)
$n=New-Object System.Windows.Forms.NotifyIcon
$n.Icon=[System.Drawing.SystemIcons]::Information
$n.Text='CS2 Radar'
$m=New-Object System.Windows.Forms.ContextMenuStrip
$o=$m.Items.Add($env:RADOPEN)
$o.add_Click({[Console]::WriteLine('open')})
$q=$m.Items.Add($env:RADEXIT)
$q.add_Click({[Console]::WriteLine('quit')})
$n.ContextMenuStrip=$m
$n.add_DoubleClick({[Console]::WriteLine('open')})
$t=New-Object System.Windows.Forms.Timer
$t.Interval=1000
$t.add_Tick({if($owner.HasExited){[System.Windows.Forms.Application]::ExitThread()}})
$t.Start()
$n.Visible=$true
[Console]::WriteLine('ready')
try {[System.Windows.Forms.Application]::Run()} finally {$n.Visible=$false;$n.Dispose()}
"""
    def loop():
        try:
            p=ps(script,dict(RADPID=str(os.getpid()),RADOPEN='顯示雷達',RADEXIT='結束雷達'))
            for line in p.stdout:callback(line.strip().decode('ascii','ignore'))
        finally:callback('failed')
    threading.Thread(target=loop,daemon=True).start()
