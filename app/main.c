// VectorTrim desktop drop target, x64. Win32 Unicode, no browser or COM bridge.
#define WIN32_LEAN_AND_MEAN
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <commdlg.h>
#include <wchar.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "winpaint.h"
#include <strsafe.h>
#define CNT(a) (sizeof(a)/sizeof((a)[0]))
#define SET(dst,src) StringCchCopyW(dst,CNT(dst),src)
#define EVT (WM_APP+1)
#define FINISH (WM_APP+2)
#define START (WM_APP+3)
#define BIG 32768

static HWND window;
static wchar_t core[4096],command[BIG],files[BIG];
static int dpi=96,fileCount;
static int px(int x){return MulDiv(x,dpi,96);}
#define UPDATE_FINISH (WM_APP+4)
#define UPDATE_EXIT (WM_APP+5)
#include "runtime.h"
static void tell(wchar_t type,const wchar_t *s){SendMessageW(window,EVT,type,(LPARAM)s);}
static DWORD run(const wchar_t *program,wchar_t *args,int capture){
 SECURITY_ATTRIBUTES sa={sizeof(sa),NULL,TRUE};HANDLE rd=NULL,wr=NULL,nul=NULL;
 STARTUPINFOW si={0};si.cb=sizeof(si);PROCESS_INFORMATION pi={0};
 if(capture){
  if(!CreatePipe(&rd,&wr,&sa,0))return 1;
  SetHandleInformation(rd,HANDLE_FLAG_INHERIT,0);
  nul=CreateFileW(L"NUL",GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,NULL);
  si.dwFlags=STARTF_USESTDHANDLES;si.hStdInput=nul;si.hStdOutput=wr;si.hStdError=nul;
 }
 BOOL ok=CreateProcessW(program,args,NULL,NULL,capture,CREATE_NO_WINDOW,NULL,core,&si,&pi);
 if(wr)CloseHandle(wr);
 if(nul&&nul!=INVALID_HANDLE_VALUE)CloseHandle(nul);
 if(!ok){if(rd)CloseHandle(rd);return 1;}
 if(capture){
  char data[2048],line[20000];int offset=0;DWORD count=0;wchar_t decoded[10000];
  while(ReadFile(rd,data,sizeof(data),&count,NULL)&&count){
   for(DWORD i=0;i<count;i++){
    if(data[i]=='\n'){
     line[offset]=0;
     if(offset>2&&line[1]=='\t'&&MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,line+2,-1,decoded,CNT(decoded)))tell((wchar_t)line[0],decoded);
     offset=0;
    }else if(data[i]!='\r' && offset<(int)sizeof(line)-1)line[offset++]=data[i];
   }
  }
  CloseHandle(rd);
 }
 DWORD rc=1;WaitForSingleObject(pi.hProcess,INFINITE);GetExitCodeProcess(pi.hProcess,&rc);
 CloseHandle(pi.hThread);CloseHandle(pi.hProcess);return rc;
}
static DWORD executeScript(const wchar_t *script,const wchar_t *args,int capture){
 wchar_t exe[4096],scr[4096];
 if(FAILED(StringCchPrintfW(scr,CNT(scr),L"%ls\\%ls",core,script))||
    FAILED(StringCchPrintfW(exe,CNT(exe),L"%ls\\python.exe",core))||
    FAILED(StringCchPrintfW(command,CNT(command),L"\"%ls\" -I -B -u \"%ls\" %ls",exe,scr,args)))return 2;
 return run(exe,command,capture);
}
static DWORD WINAPI worker(void *unused){
 (void)unused;
 DWORD code=1;
 tell('P',L"2 正在校验内置组件");
 if(!runtime())tell('E',L"无法准备内置组件。请检查用户目录权限和磁盘空间。");
 else{
  wchar_t owner[64];
  StringCchPrintfW(owner,CNT(owner),L"%llu",(unsigned long long)(UINT_PTR)window);
  SetEnvironmentVariableW(L"VT_WINDOW",owner);
  code=executeScript(L"run.py",files,1);
 }
 PostMessageW(window,FINISH,code,0);return 0;
}
static DWORD WINAPI updater(void *param){
 int apply=param!=NULL;
 if(!runtime())tell('e',L"无法准备内置组件。请检查文件和磁盘空间。");
 else{
  wchar_t args[180];
  if(apply)StringCchPrintfW(args,CNT(args),L"--apply %ls",offer);
  else SET(args,L"--check");
  executeScript(L"updates.py",args,1);
 }
 PostMessageW(window,UPDATE_FINISH,0,0);return 0;
}
static void checkUpdate(int apply){
 if(phase==BUSY||upRunning||(apply&&(updateState!=UP_NEW||!offer[0])))return;
 updateStart(apply);
 HANDLE th=CreateThread(NULL,0,updater,apply?(LPVOID)(UINT_PTR)1:NULL,0,NULL);
 if(th)CloseHandle(th);else updateEnd();
 InvalidateRect(window,NULL,FALSE);
}
static void bad(const wchar_t *msg){MessageBoxW(window,msg,L"PDFVectorTrim",MB_ICONINFORMATION|MB_OK);}
static void begin(void){
 if(phase==BUSY||upRunning||!files[0])return;
 startJob(fileCount);
 InvalidateRect(window,NULL,FALSE);
 HANDLE th=CreateThread(NULL,0,worker,NULL,0,NULL);
 if(th)CloseHandle(th);else PostMessageW(window,FINISH,1,0);
}
static int appendFile(const wchar_t *s,int i){
 if(i>=24 || !s || !s[0]||wcschr(s,'\"')||!wcsrchr(s,'.')||_wcsicmp(wcsrchr(s,'.'),L".pdf")!=0)return 0;
 fileCount=i+1;size_t n=wcslen(files);
 return SUCCEEDED(StringCchPrintfW(files+n,CNT(files)-n,L"\"%ls\" ",s));
}
static void pick(void){
 if(phase==BUSY)return;
 static wchar_t value[BIG];ZeroMemory(value,sizeof(value));OPENFILENAMEW dlg={0};dlg.lStructSize=sizeof(dlg);dlg.hwndOwner=window;
 dlg.lpstrTitle=L"选择需要优化的 PDF";dlg.lpstrFilter=L"PDF 文件\0*.pdf\0\0";dlg.lpstrFile=value;dlg.nMaxFile=CNT(value);
 dlg.Flags=OFN_EXPLORER|OFN_NOCHANGEDIR|OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_ALLOWMULTISELECT;
 if(!GetOpenFileNameW(&dlg)){
  if(CommDlgExtendedError()!=0)bad(L"未能读取所选路径，请减少文件数量或缩短文件名。");
  return;
 }
 files[0]=0;
 wchar_t *t=value+wcslen(value)+1;
 if(!*t){if(!appendFile(value,0)){bad(L"请选择 PDF 文件。");return;}}
 else{
  int count=0;wchar_t path[4096];
  for(;*t;t+=wcslen(t)+1){
   if(FAILED(StringCchPrintfW(path,CNT(path),L"%ls\\%ls",value,t))||!appendFile(path,count++)){
     bad(L"请选择不超过 24 份 PDF，并检查路径长度。");return;
   }
  }
 }
 begin();
}
static void activate(HWND h,int id){
 const wchar_t *url=linkURL(id);
 if(url){
  if(showHelp==2&&(INT_PTR)ShellExecuteW(h,L"open",url,NULL,NULL,SW_SHOWNORMAL)<=32)
   MessageBoxW(h,url,L"无法打开默认浏览器，请复制网址",MB_ICONINFORMATION|MB_OK);
  return;
 }
 if(upRunning&&id!=MINI&&id!=CLOSE_APP)return;
 switch(id){
 case SELECT_PDF:pick();break;
 case FOLDER:{
  if(phase!=DONE||!jobs[idx].out[0])break;
  wchar_t d[4096];SET(d,jobs[idx].out);wchar_t *k=wcsrchr(d,L'\\');
  if(k){*k=0;if((INT_PTR)ShellExecuteW(h,L"open",d,NULL,NULL,SW_SHOWNORMAL)<=32)bad(L"无法打开副本文件夹。");}
  break;
 }
 case PREV:case NEXT:
  if(phase==DONE&&!showHelp)idx=bound(idx+(id==NEXT?1:-1),num-1);
  break;
 case HELP:showHelp=showHelp==1?0:1;break;
 case UP_CHECK:checkUpdate(0);break;
 case UP_APPLY:checkUpdate(1);break;
 case BACK:showHelp=0;break;
 case MINI:ShowWindow(h,SW_MINIMIZE);break;
 case CLOSE_APP:SendMessageW(h,WM_CLOSE,0,0);return;
 }
 hover=focusId=0;InvalidateRect(h,NULL,FALSE);
}
static int targetAt(LPARAM lp){
 return hit(MulDiv((short)LOWORD(lp),96,dpi),MulDiv((short)HIWORD(lp),96,dpi));
}
static LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
 static int pressed;
 switch(msg){
 case WM_ERASEBKGND:return 1;
 case WM_NCHITTEST:{
  POINT p={(short)LOWORD(lp),(short)HIWORD(lp)};ScreenToClient(h,&p);
  if(p.y>=0&&p.y<px(56)&&p.x>=0&&p.x<px(364))return HTCAPTION;
  return HTCLIENT;
 }
 case WM_NCLBUTTONDBLCLK:if(wp==HTCAPTION)return 0;break;
 case WM_PAINT:{
  PAINTSTRUCT ps;HDC s=BeginPaint(h,&ps);HDC dst=CreateCompatibleDC(s);RECT ar;GetClientRect(h,&ar);
  HBITMAP bmp=CreateCompatibleBitmap(s,ar.right,ar.bottom);HGDIOBJ b=SelectObject(dst,bmp);
  if(bmp&&b){
   paintUI(dst,dpi);BitBlt(s,0,0,ar.right,ar.bottom,dst,0,0,SRCCOPY);
   SelectObject(dst,b);
  }else paintUI(s,dpi);
  DeleteObject(bmp);DeleteDC(dst);EndPaint(h,&ps);return 0;
 }
 case WM_MOUSEMOVE:{
  int id=targetAt(lp);
  if(id!=hover){hover=id;InvalidateRect(h,NULL,FALSE);}
  TRACKMOUSEEVENT t={sizeof(t),TME_LEAVE,h,0};TrackMouseEvent(&t);
  SetCursor(LoadCursorW(NULL,id&&id!=CLOSE_APP&&id!=MINI?IDC_HAND:IDC_ARROW));return 0;
 }
 case WM_MOUSELEAVE:hover=0;InvalidateRect(h,NULL,FALSE);return 0;
 case WM_LBUTTONDOWN:pressed=targetAt(lp);if(pressed)SetCapture(h);return 0;
 case WM_CAPTURECHANGED:pressed=0;return 0;
 case WM_LBUTTONUP:{
  int id=pressed;pressed=0;if(GetCapture()==h)ReleaseCapture();
  if(id&&id==targetAt(lp))activate(h,id);return 0;
 }
 case WM_KEYDOWN:
  if(upRunning&&wp!=VK_TAB&&wp!=VK_RETURN&&wp!=VK_SPACE)return 0;
  if(wp==VK_F1)activate(h,HELP);
  else if(wp==VK_TAB){focusId=tabNext(GetKeyState(VK_SHIFT)<0);hover=0;InvalidateRect(h,NULL,FALSE);}
  else if(wp==VK_ESCAPE){
   if(showHelp)activate(h,BACK);
   else if(phase==DONE){phase=HOME;focusId=hover=0;InvalidateRect(h,NULL,FALSE);}
   else if(phase!=BUSY)DestroyWindow(h);
  }else if(wp==VK_LEFT||wp==VK_RIGHT)activate(h,wp==VK_LEFT?PREV:NEXT);
  else if(wp=='O'&&GetKeyState(VK_CONTROL)<0&&phase!=BUSY){showHelp=0;activate(h,SELECT_PDF);}
  else if(wp==VK_RETURN||wp==VK_SPACE)activate(h,focusId?focusId:showHelp?BACK:SELECT_PDF);
  return 0;
 case WM_DROPFILES:{
  HDROP drop=(HDROP)wp;
  if(phase==BUSY||upRunning){DragFinish(drop);bad(L"当前任务正在处理，请等结束后再拖入下一组文件。");return 0;}
  UINT n=DragQueryFileW(drop,0xFFFFFFFF,NULL,0);wchar_t path[4096];int ok=n>0&&n<=24;files[0]=0;
  for(UINT i=0;ok&&i<n;i++){
   if(DragQueryFileW(drop,i,NULL,0)>=CNT(path)||!DragQueryFileW(drop,i,path,CNT(path))||!appendFile(path,(int)i))ok=0;
  }
  DragFinish(drop);if(ok)begin();else bad(L"请拖入 1 至 24 份 PDF 文件。");return 0;
 }
 case START:begin();return 0;
 case EVT:
  if(upRunning){
   updateEvent((unsigned)wp,(const wchar_t*)lp);
   if(wp=='z')PostMessageW(h,UPDATE_EXIT,0,0);
  }else receive((unsigned)wp,(const wchar_t*)lp);
  InvalidateRect(h,NULL,FALSE);return 0;
 case UPDATE_FINISH:updateEnd();InvalidateRect(h,NULL,FALSE);return 0;
 case UPDATE_EXIT:DestroyWindow(h);return 0;
 case FINISH:finishJob((int)wp);InvalidateRect(h,NULL,FALSE);return 0;
 case WM_CLOSE:
  if(phase==BUSY||upRunning){bad(L"正在处理，请结束后再关闭窗口。");return 0;}
  DestroyWindow(h);return 0;
 case WM_DESTROY:PostQuitMessage(0);return 0;
 }
 return DefWindowProcW(h,msg,wp,lp);
}
int WINAPI wWinMain(HINSTANCE inst,HINSTANCE prev,LPWSTR cmd,int show){
 (void)prev;(void)cmd;(void)show;
 SetProcessDPIAware();
 SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32|LOAD_LIBRARY_SEARCH_APPLICATION_DIR);
 if(!wcscmp(cmd,L"--self-test")){
  if(!initGfx())return 8;
  closeGfx();
  return runtime()?(int)executeScript(L"run.py",L"--self-test",0):9;
 }
 /* Noninteractive integration test. Same pipeline, no Illustrator launch. */
 if(!wcsncmp(cmd,L"--no-open ",10)){
  int count=0;LPWSTR *args=CommandLineToArgvW(GetCommandLineW(),&count);int ok=0;
  if(args&&count>2&&!wcscmp(args[1],L"--no-open")){
   ok=1;
   for(int i=2;i<count;i++)if(!appendFile(args[i],i-2)){ok=0;break;}
  }
  if(args)LocalFree(args);
  if(!ok||!runtime())return 9;
  static wchar_t arg[BIG];
  if(FAILED(StringCchPrintfW(arg,CNT(arg),L"--no-open %ls",files)))return 10;
  return (int)executeScript(L"run.py",arg,0);
 }
 HDC scr=GetDC(NULL);dpi=GetDeviceCaps(scr,LOGPIXELSX);ReleaseDC(NULL,scr);
 if(dpi<72)dpi=96;
 if(!initGfx()){
  MessageBoxW(NULL,L"无法初始化 Windows 图形组件。",L"PDFVectorTrim",MB_OK|MB_ICONERROR);return 1;
 }
 WNDCLASSW wc={0};wc.hInstance=inst;wc.lpszClassName=L"PDFVectorTrim.Desktop.1";wc.lpfnWndProc=proc;
 wc.hCursor=LoadCursorW(NULL,IDC_ARROW);wc.hIcon=LoadIconW(inst,MAKEINTRESOURCEW(101));
 RegisterClassW(&wc);
 DWORD style=WS_POPUP|WS_SYSMENU|WS_MINIMIZEBOX;
 int width=px(W),height=px(H);
 window=CreateWindowExW(WS_EX_ACCEPTFILES|WS_EX_APPWINDOW,wc.lpszClassName,L"PDFVectorTrim " VT_VERSION L"  ·  PDF 矢量优化",style,
 (GetSystemMetrics(SM_CXSCREEN)-width)/2,(GetSystemMetrics(SM_CYSCREEN)-height)/2,width,height,NULL,NULL,inst,NULL);
 if(!window){closeGfx();return 1;}
 DWORD round=2,dark=1;COLORREF edge=RGB(59,60,66);
 DwmSetWindowAttribute(window,20,&dark,sizeof dark);
 DwmSetWindowAttribute(window,33,&round,sizeof round);
 DwmSetWindowAttribute(window,34,&edge,sizeof edge);
 DragAcceptFiles(window,TRUE);
 ShowWindow(window,SW_SHOWNORMAL);UpdateWindow(window);
 int ac=0;LPWSTR *args=CommandLineToArgvW(GetCommandLineW(),&ac);int ok=1;
 if(args&&ac>1){
  files[0]=0;
  for(int i=1;i<ac;i++)if(!appendFile(args[i],i-1)){ok=0;break;}
  if(ok)PostMessageW(window,START,0,0);else bad(L"请拖入 1 至 24 份 PDF 文件。");
 }
 if(args)LocalFree(args);
 MSG msg;while(GetMessageW(&msg,NULL,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}
 closeGfx();return 0;
}
