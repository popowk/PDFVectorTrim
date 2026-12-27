#include <windows.h>
#include <shlobj.h>
#include <strsafe.h>
#define CNT(a) (sizeof(a)/sizeof((a)[0]))
static wchar_t core[4096];
#include "../app/runtime.h"

int wmain(int argc,wchar_t **argv){
 if(argc!=2||!SetCurrentDirectoryW(argv[1]))return 1;
 if(!payloadFiles(argv[1],1)||!payloadFiles(argv[1],0))return 2;
 if(!CreateDirectoryW(L"extra",NULL))return 3;
 if(payloadFiles(argv[1],0)||!wcsstr(runtimeMessage(),L"目录")||!RemoveDirectoryW(L"extra"))return 4;
 if(!CopyFileW(L"run.py",L"unexpected.py",TRUE))return 5;
 if(payloadFiles(argv[1],0)||!DeleteFileW(L"unexpected.py"))return 6;
 if(!payloadFiles(argv[1],0)||runtimeProblem!=NULL)return 7;
 HANDLE f=CreateFileW(L"run.py",GENERIC_WRITE,0,NULL,OPEN_EXISTING,0,NULL);
 if(f==INVALID_HANDLE_VALUE)return 8;
 if(payloadFiles(argv[1],0)||!wcsstr(runtimeMessage(),L"无法读取"))return 9;
 if(!SetEndOfFile(f)||!CloseHandle(f))return 10;
 if(payloadFiles(argv[1],0)||!wcsstr(runtimeMessage(),L"不一致"))return 11;
 if(!DeleteFileW(L"run.py"))return 12;
 if(payloadFiles(argv[1],0)||!wcsstr(runtimeMessage(),L"缺失")||
    GetFileAttributesW(L"run.py")!=INVALID_FILE_ATTRIBUTES)return 13;
 return 0;
}
