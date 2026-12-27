/* Offline, version-scoped runtime. All paths and bytes come from this EXE's
 * RCDATA, never a neighboring core directory or a working-directory script. */
#pragma once
#include <bcrypt.h>
#include "vtbuild.h"

/* Only one processing or comparison worker can own the runtime at a time. */
static const wchar_t *runtimeProblem;
static int runtimeFailed(const wchar_t *message){
 runtimeProblem=message;
 return 0;
}
static const wchar_t *runtimeMessage(void){
 return runtimeProblem?runtimeProblem:L"无法准备本地组件，已停止。请检查可用空间、目录权限和安全软件记录。";
}
static int normalDir(const wchar_t *path,int make){
 if(make&&!CreateDirectoryW(path,NULL)&&GetLastError()!=ERROR_ALREADY_EXISTS)return 0;
 DWORD a=GetFileAttributesW(path);
 return a!=INVALID_FILE_ATTRIBUTES&&(a&FILE_ATTRIBUTE_DIRECTORY)&&!(a&FILE_ATTRIBUTE_REPARSE_POINT);
}
static int fileMatches(const wchar_t *path,const BYTE *src,DWORD size){
 HANDLE f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                      FILE_FLAG_OPEN_REPARSE_POINT|FILE_FLAG_SEQUENTIAL_SCAN,NULL);
 if(f==INVALID_HANDLE_VALUE){
  DWORD error=GetLastError();
  if(error==ERROR_FILE_NOT_FOUND||error==ERROR_PATH_NOT_FOUND)
   return runtimeFailed(L"本地组件缺失，已停止。请查看安全软件记录，保留已隔离的文件。");
  return runtimeFailed(L"无法读取本地组件，已停止。请检查文件占用和访问权限。");
 }
 BY_HANDLE_FILE_INFORMATION meta={0};int good=GetFileInformationByHandle(f,&meta)&&
  meta.nNumberOfLinks==1&&!(meta.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT)&&!meta.nFileSizeHigh&&meta.nFileSizeLow==size;
 BYTE data[32768];
 for(DWORD k=0;good&&k<size;){
  DWORD n=0,want=size-k>(DWORD)sizeof(data)?(DWORD)sizeof(data):size-k;
  if(!ReadFile(f,data,want,&n,NULL)){
   CloseHandle(f);
   return runtimeFailed(L"本地组件读取失败，已停止。请检查磁盘和访问权限。");
  }
  good=n==want&&!memcmp(data,src+k,want);
  if(!good)break;
  k+=n;
 }
 CloseHandle(f);
 return good?1:runtimeFailed(L"本地组件与内置文件不一致，已停止。请核对版本和文件来源。");
}
/* The runtime is closed to additional files and links. Validate the full tree,
 * including importable Windows DLLs and Python modules outside the manifest. */
static int countFiles(const wchar_t *path,DWORD *left,int level){
 wchar_t pattern[1050],child[1050];
 if(level>16||FAILED(StringCchPrintfW(pattern,CNT(pattern),L"%ls\\*",path)))return 0;
 WIN32_FIND_DATAW item;
 HANDLE search=FindFirstFileW(pattern,&item);
 if(search==INVALID_HANDLE_VALUE)return 0;
 int ok=1,seen=0;
 do{
  if(!wcscmp(item.cFileName,L".")||!wcscmp(item.cFileName,L".."))continue;
  if(item.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT){ok=0;break;}
  if(item.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY){
   if(FAILED(StringCchPrintfW(child,CNT(child),L"%ls\\%ls",path,item.cFileName))||
      !countFiles(child,left,level+1)){ok=0;break;}
  }else{
   if(!*left){ok=0;break;}
   --*left;
  }
  seen=1;
 }while(FindNextFileW(search,&item));
 if(GetLastError()!=ERROR_NO_MORE_FILES)ok=0;
 FindClose(search);
 return ok&&seen;
}
static int payloadFiles(const wchar_t *root,int create){
 runtimeProblem=NULL;
 HRSRC r=FindResourceW(NULL,MAKEINTRESOURCEW(320),RT_RCDATA);
 if(!r)return 0;
 DWORD size=SizeofResource(NULL,r);
 const BYTE *data=(const BYTE*)LockResource(LoadResource(NULL,r));
 if(!data||size<8||memcmp(data,"VTB1",4))return 0;
 DWORD n,cur=8;memcpy(&n,data+4,4);
 if(n<10||n>600)return 0;
 for(DWORD i=0;i<n;i++){
  DWORD sl,length;
  if(size-cur<8)return 0;
  memcpy(&sl,data+cur,4);memcpy(&length,data+cur+4,4);cur+=8;
  if(!sl||sl>127||sl>size-cur||length>size-cur-sl)return 0;
  wchar_t name[132],full[1024];
  for(DWORD j=0;j<sl;j++){
   BYTE c=data[cur+j];
   if(c<33||c>126||c==':'||c=='\\')return 0;
   name[j]=c=='/'?L'\\':c;
  }
  name[sl]=0;cur+=sl;
  if(wcsstr(name,L"..")||name[0]=='\\'||FAILED(StringCchPrintfW(full,CNT(full),L"%ls\\%ls",root,name)))return 0;
  for(wchar_t *p=full+wcslen(root)+1;*p;p++)if(*p=='\\'){
   *p=0;if(!normalDir(full,create))return 0;*p='\\';
  }
  if(create){
   HANDLE f=CreateFileW(full,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
   if(f==INVALID_HANDLE_VALUE)return 0;
   DWORD nw=0;int ok=WriteFile(f,data+cur,length,&nw,NULL)&&nw==length;
   CloseHandle(f);
   if(!ok)return 0;
  }
  if(!fileMatches(full,data+cur,length))return 0;
  cur+=length;
 }
 if(cur!=size)return 0;
 if(!countFiles(root,&n,0)||n)
  return runtimeFailed(L"本地组件目录不完整或包含额外文件，已停止。请核对安全软件记录。");
 return 1;
}
static int runtime(void){
 runtimeProblem=NULL;
 wchar_t home[MAX_PATH],base[640],stage[768];unsigned char rand[8];
 if(FAILED(SHGetFolderPathW(NULL,CSIDL_LOCAL_APPDATA,NULL,SHGFP_TYPE_CURRENT,home)))return 0;
 if(FAILED(StringCchPrintfW(base,CNT(base),L"%ls\\PDFVectorTrim",home))||!normalDir(base,1))return 0;
 if(FAILED(StringCchCatW(base,CNT(base),L"\\runtime"))||!normalDir(base,1))return 0;
 if(FAILED(StringCchPrintfW(core,CNT(core),L"%ls\\%ls",base,VT_CACHE)))return 0;
 /* Never recreate a missing or quarantined member of an existing installation. */
 if(GetFileAttributesW(core)!=INVALID_FILE_ATTRIBUTES)
  return normalDir(core,0)&&payloadFiles(core,0);
 if(GetLastError()!=ERROR_FILE_NOT_FOUND)return 0;
 if(BCryptGenRandom(NULL,rand,sizeof(rand),BCRYPT_USE_SYSTEM_PREFERRED_RNG))return 0;
 ULONGLONG nonce=0;memcpy(&nonce,rand,sizeof(rand));
 if(FAILED(StringCchPrintfW(stage,CNT(stage),L"%ls-%016llx",core,nonce)))return 0;
 if(!CreateDirectoryW(stage,NULL)||!normalDir(stage,0)||!payloadFiles(stage,1))return 0;
 if(MoveFileW(stage,core))return 1;
 /* Concurrent first launch may have finished first. Never execute from staging. */
 return normalDir(core,0)&&payloadFiles(core,0);
}
