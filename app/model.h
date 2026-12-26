/* Shared by the Win32 window, native preview and interaction tests. */
#pragma once
#include <wchar.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#define VT_EDITION L"许乘凤专用版"
#define VT_TITLE L"PDFVectorTrim  ·  " VT_EDITION
#define W 624
#define H 448
#define MAX_JOB 24
#define ARR(a) (sizeof(a)/sizeof((a)[0]))
typedef uint32_t Ink;
enum {NONE, SELECT_PDF, FOLDER, HELP, MINI, CLOSE_APP, PREV, NEXT, BACK, UP_CHECK, UP_APPLY, LINK_REPO, LINK_SITE, TO_AI, TO_SVG, TO_PPTX, FIGURES, COMPARE};
enum {HOME, BUSY, DONE};
enum {UNCHANGED, VECTOR, COMPRESSED, AS_SVG, AS_PPTX};
typedef struct {
 wchar_t name[1024],out[4096],input[36],output[36],delta[36],pages[60],original[4096],hashPair[140],desc[520],hint[512],error[900];
 int mode,ratio,sent;
} Row;
static Row jobs[MAX_JOB];
static int outputKind,figuresOnly,reviewBusy;
static wchar_t reviewPath[4096],reviewError[512];
static int comparable(const Row *row){
 const wchar_t *s=row->hashPair,*hex=L"0123456789abcdef";
 return row->original[0]&&row->out[0]&&wcslen(s)==129&&s[64]==' '&&wcsspn(s,hex)==64&&wcsspn(s+65,hex)==64;
}
static int phase,showHelp,hover,percent,num,idx,expected,focusId;
static wchar_t statusText[500];
static void copyText(wchar_t *out,size_t n,const wchar_t *src) {
 size_t len=wcslen(src);
 if(len>=n)len=n-1;
 if(len&&src[len-1]>=0xd800&&src[len-1]<=0xdbff)len--;
 wmemcpy(out,src,len);out[len]=0;
}
#define putText(a,b) copyText(a,ARR(a),b)
enum {UP_IDLE,UP_WORK,UP_NEW,UP_OK,UP_FAIL};
static int updateState,upRunning;
static wchar_t updateMessage[512],offer[144],offerVersion[23];
static void updateStart(int apply){
 upRunning=1;updateState=UP_WORK;showHelp=2;focusId=hover=0;
 if(!apply)offer[0]=offerVersion[0]=0;
 putText(updateMessage,apply?L"正在重新核对发布信息":L"正在连接 GitHub");
}
static void updateEvent(unsigned key,const wchar_t *v){
 if(key=='u'){
  size_t n=wcslen(v),a=wcscspn(v,L" ");
  if(n<ARR(offer)&&a>0&&a<ARR(offerVersion)&&n>a+66
     &&wcsspn(v,L"0123456789.")==a&&v[a]==L' '&&wcsspn(v+a+1,L"0123456789abcdef")==64
     &&v[a+65]==L' '&&wcsspn(v+a+66,L"0123456789")==n-a-66){
   putText(offer,v);copyText(offerVersion,a+1,v);updateState=UP_NEW;
   swprintf(updateMessage,ARR(updateMessage),L"发现新版本  %ls",offerVersion);
  }else{updateState=UP_FAIL;putText(updateMessage,L"版本信息不完整，更新已取消。");}
 }else if(key=='t'||key=='d'||key=='e'||key=='z'){
  putText(updateMessage,v);
  if(key=='d')updateState=UP_OK;
  if(key=='e')updateState=UP_FAIL;
 }
}
static void updateEnd(void){
 upRunning=0;
 if(updateState==UP_WORK)updateEvent('e',L"更新组件未能完成检查，请稍后重试。");
}
static int bound(int n,int cap){return n<0?0:n>cap?cap:n;}
static void startJob(int n){
 memset(jobs,0,sizeof(jobs));num=idx=hover=focusId=showHelp=0;
 reviewPath[0]=reviewError[0]=0;reviewBusy=0;
 expected=n;phase=BUSY;percent=1;
 putText(statusText,L"正在启动处理程序");
}
static void receive(unsigned key,const wchar_t *v){
 if(key=='F'){
  if(num>=MAX_JOB)return;
  idx=num++;putText(jobs[idx].name,v);percent=0;
  return;
 }
 Row *j=&jobs[idx];
 switch(key){
 case 'P':{wchar_t *end;percent=bound((int)wcstol(v,&end,10),100);putText(statusText,*end?end+1:end);break;}
 case 'I':putText(j->original,v);break;
 case 'X':putText(j->hashPair,v);break;
 case 'J':putText(reviewError,v);break;
 case 'L':putText(reviewPath,v);break;
 case 'O':putText(j->out,v);break;
 case 'S':putText(j->input,v);break;
 case 'T':putText(j->output,v);break;
 case 'R':putText(j->delta,v);break;
 case 'V':putText(j->pages,v);break;
 case 'G':j->ratio=bound((int)wcstol(v,NULL,10),10000);break;
 case 'H':putText(j->hint,v);break;
 case 'D':putText(j->desc,v);break;
 case 'E':putText(j->error,v);break;
 case 'K':j->mode=!wcscmp(v,L"svg")?AS_SVG:!wcscmp(v,L"pptx")?AS_PPTX:!wcscmp(v,L"vector")?VECTOR:!wcscmp(v,L"compressed")?COMPRESSED:UNCHANGED;break;
 case 'A':j->sent=!wcscmp(v,L"sent");break;
 }
}
static void finishJob(int code){
 if(num==0)num=1;
 int failed=0;
 for(int i=0;i<num;i++){
  if(!jobs[i].out[0]&&!jobs[i].error[0])
   putText(jobs[i].error,L"处理未完成，请检查解压目录和运行组件。");
  if(jobs[i].error[0])failed++;
 }
 if(num<expected&&num<MAX_JOB&&!jobs[num-1].error[0]){
  putText(jobs[num].error,L"批处理提前结束，尚有文件未处理。");
  num++;failed++;
 }
 if(code&&!failed)putText(jobs[num-1].error,L"程序提前退出，请检查已保存的副本。");
 idx=0;
 for(int i=0;i<num;i++)if(jobs[i].error[0]){idx=i;break;}
 phase=DONE;hover=focusId=0;
}
static const wchar_t *basenameOf(const wchar_t *s) {
 const wchar_t *k=wcsrchr(s,L'\\');
 if(!k)k=wcsrchr(s,L'/');
 return k?k+1:s;
}
static int inBox(int x,int y,int l,int t,int w,int h){
 return x>=l&&x<l+w&&y>=t&&y<t+h;
}
/* Fixed destinations only. Update metadata never selects the browser URL. */
static const wchar_t *linkURL(int id){
 if(id==LINK_REPO)return L"https://github.com/popowk/PDFVectorTrim";
 if(id==LINK_SITE)return L"https://tmd.pet/";
 return NULL;
}
static int hit(int x,int y){
 if(inBox(x,y,575,0,49,56))return CLOSE_APP;
 if(inBox(x,y,529,0,46,56))return MINI;
 if(showHelp==2){
  if(inBox(x,y,24,241,348,64))return LINK_REPO;
  if(inBox(x,y,384,241,216,64))return LINK_SITE;
 }
 if(upRunning||reviewBusy)return NONE;
 if(inBox(x,y,475,8,40,40))return HELP;
 if(phase!=BUSY&&inBox(x,y,364,9,104,38))return UP_CHECK;
 if(showHelp==2){
  if(inBox(x,y,25,329,124,42))return BACK;
  if(inBox(x,y,451,329,148,42))return updateState==UP_NEW?UP_APPLY:UP_CHECK;
  return NONE;
 }
 if(showHelp)return inBox(x,y,474,330,124,40)?BACK:NONE;
 if(phase==HOME){
  if(inBox(x,y,24,76,576,249))return SELECT_PDF;
  if(inBox(x,y,24,340,130,41))return TO_AI;
  if(inBox(x,y,154,340,84,41))return TO_SVG;
  if(inBox(x,y,238,340,90,41))return TO_PPTX;
  if(inBox(x,y,448,340,152,41))return FIGURES;
 }
 if(phase==DONE){
  if(inBox(x,y,456,328,144,42))return SELECT_PDF;
  if(comparable(&jobs[idx])&&inBox(x,y,226,328,172,42))return COMPARE;
  if(jobs[idx].out[0]&&inBox(x,y,24,328,148,42))return FOLDER;
  if(num>1&&idx>0&&inBox(x,y,476,79,34,34))return PREV;
  if(num>1&&idx+1<num&&inBox(x,y,566,79,34,34))return NEXT;
 }
 return NONE;
}
static int tabNext(int backwards){
 if(reviewBusy)return NONE;
 int order[10],n=0;
 if(showHelp==2){
  order[n++]=LINK_REPO;order[n++]=LINK_SITE;
  if(!upRunning){order[n++]=BACK;order[n++]=updateState==UP_NEW?UP_APPLY:UP_CHECK;}
 }
 else if(showHelp)order[n++]=BACK;
 else if(phase!=BUSY){
  order[n++]=SELECT_PDF;
  if(phase==HOME){order[n++]=TO_AI;order[n++]=TO_SVG;order[n++]=TO_PPTX;order[n++]=FIGURES;}
  if(phase==DONE){
   if(comparable(&jobs[idx]))order[n++]=COMPARE;
   if(jobs[idx].out[0])order[n++]=FOLDER;
   if(idx>0)order[n++]=PREV;
   if(idx+1<num)order[n++]=NEXT;
  }
 }
 if(phase!=BUSY&&showHelp!=2)order[n++]=UP_CHECK;
 if(!upRunning)order[n++]=HELP;
 for(int i=0;i<n;i++)if(order[i]==focusId)return order[(i+n+(backwards?-1:1))%n];
 return order[backwards?n-1:0];
}
