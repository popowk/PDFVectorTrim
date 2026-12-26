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
 if(payloadFiles(argv[1],0)||!RemoveDirectoryW(L"extra"))return 4;
 if(!CopyFileW(L"VERSION",L"unexpected.py",TRUE))return 5;
 if(payloadFiles(argv[1],0)||!DeleteFileW(L"unexpected.py"))return 6;
 if(!payloadFiles(argv[1],0)||!DeleteFileW(L"VERSION"))return 7;
 if(payloadFiles(argv[1],0)||GetFileAttributesW(L"VERSION")!=INVALID_FILE_ATTRIBUTES)return 8;
 return 0;
}
