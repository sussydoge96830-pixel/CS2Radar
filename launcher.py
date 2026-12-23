from runtime4 import *
def notice(text):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,text,'慧嫝交易雷達',48)
def install():
    import ctypes
    if ctypes.windll.user32.MessageBoxW(None,'安裝至個人資料夾，建立桌面捷徑並在登入 Windows 後背景啟動。可在「偏好設定」關閉。安裝完成後立即查價，預設啟動及每輪掃完會傳 Discord 摘要，可在「設定」關閉。','安裝慧嫝交易雷達',33)!=1:return
    if not Path(sys.executable).with_name('pythonw.exe').exists():raise FileNotFoundError()
    import msvcrt
    lock=(app/'instance.lock').open('a+b')
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:notice('請先從右下角系統匣結束雷達，再重新安裝。');return
    if ver(read(app/'current.json',initial))>ver(initial):notice('已安裝較新的版本。');return
    for name in ['launcher.py','runtime4.py','radar-4.1.0.py']:
        atomic(app/name,Path(__file__).with_name(name).read_bytes())
    save(app/'current.json',initial)
    shortcut('Desktop')
    settings=options()
    if settings.get('startup',True):
        try:shortcut('Startup');settings['startup']=True
        except Exception:settings['startup']=False;notice('未能加入登入啟動。仍可使用桌面捷徑。')
    save(prefs,settings)
    lock.close()
    subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')),str(app/'launcher.py')],cwd=app)
def launch():
    import msvcrt
    lock=(app/'instance.lock').open('a+b')
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:(app/'show').touch();return
    current=read(app/'current.json',initial)
    ver(current)
    ready=app/'ready'
    candidate=None
    while True:
        v=candidate or current
        ready.unlink(missing_ok=True)
        args=[sys.executable,str(app/('radar-'+v+'.py'))]
        if '--tray' in sys.argv:args+=['--tray']
        child=subprocess.Popen(args,cwd=app)
        for _ in range(300):
            if ready.exists() or child.poll()!=None:break
            time.sleep(.1)
        if not ready.exists():
            if child.poll()==None:child.terminate();child.wait()
            if candidate:
                save(app/'failed.json',candidate);candidate=None;notice('新版啟動失敗，將重新開啟原版本。');continue
            notice('啟動失敗，請用安裝包中的診斷工具檢查 Python。');return
        if candidate:
            current=candidate;candidate=None;save(app/'current.json',current)
        code=child.wait()
        if code!=42:return
        data=read(app/'pending.json',{})
        try:
            nv=data['v']
            if ver(nv)<=ver(current) or not data['id'] or data['id']!=options()['id']:raise ValueError()
            verified((app/('radar-'+nv+'.py')).read_bytes(),nv,data['digest'])
            candidate=nv
        except Exception:notice('更新驗證失敗，將留在目前版本。')
if __name__=='__main__':
    try:
        app.mkdir(parents=True,exist_ok=True)
        if '--install' in sys.argv:install()
        else:launch()
    except Exception as e:notice('啟動器錯誤 '+type(e).__name__+'。請查看說明。')
