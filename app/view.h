/* Layout in device-independent pixels. All glyphs except text use native paths. */
#pragma once
#include "model.h"
#include "vtbuild.h"
static int lightUI;
#define TONE(d,l) (lightUI?(l):(d))
#define PANEL TONE(0x151618,0xffffff)
#define BOARD TONE(0x1b1c20,0xf7f8fb)
#define EDGE TONE(0x303137,0xe1e3eb)
#define HIGH TONE(0xf3f4f8,0x20212a)
#define MID TONE(0xadaeb9,0x555966)
#define LOW TONE(0x9799a6,0x626676)
#define PURPLE TONE(0xb2aaff,0x5a47cb)
#define MINT TONE(0x76d6af,0x087c58)
#define AMBER TONE(0xf0be7a,0x96550d)
#define LFT 0
#define CTR 1
#define RGT 2
#define label(s,x,y,w,sz,wt,c) txt((s),(x),(y),(w),(sz),(wt),(c),LFT)
#define center(s,x,y,w,sz,wt,c) txt((s),(x),(y),(w),(sz),(wt),(c),CTR)
static Ink mixInk(Ink a,Ink b,double t){
 Ink z=0;t=t<0?0:t>1?1:t;
 for(int i=0;i<=16;i+=8)z|=(Ink)(((a>>i)&255)*(1-t)+((b>>i)&255)*t+.5)<<i;
 return z;
}
static int hot(int id){return hover==id||focusId==id;}
static void focusRing(int id,float x,float y,float w,float h){
 if(focusId==id)rr(x-3,y-3,w+6,h+6,10,0,PURPLE,1.4f);
}
static void check(float x,float y,float k,Ink color,float wt){
 seg(x-5*k,y,x-1.5f*k,y+3.5f*k,color,wt);seg(x-1.5f*k,y+3.5f*k,x+5*k,y-4*k,color,wt);
}
static void logo(float x,float y,float n){
 grad(x,y,n,n,n/4,0x877bf5,0x5c51d1,0x9991fa);
 bez(x+n*.19f,y+n*.73f,x+n*.55f,y+n*.73f,x+n*.45f,y+n*.27f,x+n*.81f,y+n*.27f,0xffffff,1.9f);
 rr(x+.107f*n,y+.647f*n,.166f*n,.166f*n,.65f,0xffffff,0,0);
 rr(x+.727f*n,y+.187f*n,.166f*n,.166f*n,.65f,0xffffff,0,0);
}
static void folderIcon(float x,float y,Ink c){
 seg(x-8,y+5,x-8,y-5,c,1.35f);seg(x-8,y-5,x-7,y-6,c,1.35f);
 seg(x-7,y-6,x-2,y-6,c,1.35f);seg(x-2,y-6,x+.5f,y-3.5f,c,1.35f);
 seg(x+.5f,y-3.5f,x+6,y-3.5f,c,1.35f);seg(x+6,y-3.5f,x+7,y-2,c,1.35f);
 seg(x-8,y+5,x-5.5f,y-.5f,c,1.35f);seg(x-5.5f,y-.5f,x+9,y-.5f,c,1.35f);
 seg(x+9,y-.5f,x+6.5f,y+6,c,1.35f);seg(x+6.5f,y+6,x-7.5f,y+6,c,1.35f);
}
static void header(void){
 seg(0,56.5f,W,56.5f,TONE(0x2a2b2f,0xe6e7ed),1);
 logo(23,15,26);
 label(L"PDFVectorTrim",59,27.5f,137,17,650,HIGH);
 rr(195,16.5f,100,23,5.5f,TONE(0x29263d,0xf0eeff),TONE(0x464063,0xded9fc),1);
 center(VT_EDITION,195,27.8f,100,12.6f,520,PURPLE);
 if(phase!=BUSY){
  Ink col=(showHelp==2||hot(UP_CHECK))?PURPLE:MID;
  if(hot(UP_CHECK))rr(366,13,101,30,6,TONE(0x303037,0xeeeef6),0,0);
  seg(382,20,382,30,col,1.35f);seg(378,26,382,30,col,1.35f);
  seg(386,26,382,30,col,1.35f);seg(376,34,388,34,col,1.35f);
  label(L"检查更新",396,28,69,13,450,col);
 }
 if(hot(HELP)||showHelp==1)rr(480,13,30,30,6,TONE(0x303037,0xeeeef6),0,0);
 ring(495,28,8,hot(HELP)?HIGH:MID,1.3f);
 center(L"?",486,27.5f,18,12,600,hot(HELP)?HIGH:MID);
 seg(522,20,522,36,TONE(0x36373b,0xe1e2eb),1);
 if(hot(MINI))rr(533,12,38,32,6,TONE(0x303137,0xe1e3eb),0,0);
 if(hot(CLOSE_APP))rr(580,12,37,32,6,0xaf394a,0,0);
 seg(547,28,557,28,hot(MINI)?HIGH:MID,1.3f);
 seg(594,23.5f,603,32.5f,hot(CLOSE_APP)?0xffffff:MID,1.3f);
 seg(603,23.5f,594,32.5f,hot(CLOSE_APP)?0xffffff:MID,1.3f);
}
static void footer(void){
 seg(0,399.5f,W,399.5f,TONE(0x2a2b30,0xe6e7ed),1);
 Ink c=TONE(0x9fa2b1,0x686e80);
 seg(25,419,32,416,c,1.25f);seg(32,416,39,419,c,1.25f);
 bez(25,419,25,426,26,429,32,432,c,1.25f);
 bez(39,419,39,426,38,429,32,432,c,1.25f);check(32,423.5f,.62f,c,1.35f);
 label(L"本机处理",47,424,62,12.5f,450,MID);dot(110,424,1.15f,TONE(0x70717e,0x9497a3));
 label(L"保留原文件",121,424,96,12.5f,450,MID);
 if(outputKind){
  const wchar_t *format=outputKind==1?L"SVG":L"PPTX";
  wchar_t hint[80];
  swprintf(hint,ARR(hint),L"%ls  ·  %ls",format,phase==DONE&&jobs[idx].out[0]?L"已保存至文件夹":L"仅导出文件");
  txt(hint,352,424,248,12.5f,500,MID,RGT);return;
 }
 rr(439,414.5f,19,19,4.5f,0x33251d,0x523724,.9f);
 center(L"Ai",439,424,19,12,650,0xffac60);
 const wchar_t *state=L"自动用 Illustrator 打开";
 if(!showHelp&&phase==DONE){
  if(jobs[idx].sent)state=L"已发送至 Illustrator";
  else if(jobs[idx].error[0])state=L"未发送至 Illustrator";
 }
 txt(state,463,424,137,12.5f,450,MID,RGT);
}
static void action(int id,float x,float y,float w,const wchar_t *name,int fileIcon){
 int active=hot(id);
 focusRing(id,x,y,w,39);
 if(id==FOLDER||id==COMPARE||(id==BACK&&showHelp==2))grad(x,y,w,39,7.5f,active?TONE(0x35363e,0xe9eaf4):TONE(0x292a30,0xffffff),active?TONE(0x2a2b31,0xf2f2fb):TONE(0x222328,0xf7f7fb),TONE(0x42434b,0xcfd2e0));
 else grad(x,y,w,39,7.5f,active?0x8275ef:0x766aec,active?0x7062df:0x6357d7,active?0xa69cf8:0x9289ef);
 if(fileIcon)folderIcon(x+23,y+19.5f,HIGH);
 center(name,x+(fileIcon?19:0),y+19.2f,w-(fileIcon?19:0),14,550,(id==FOLDER||id==COMPARE||(id==BACK&&showHelp==2))?HIGH:0xffffff);
}
static void anchor(float x,float y,float a){
 rr(x-a/2,y-a/2,a,a,1.1f,TONE(0x282642,0xffffff),TONE(0xc0baff,0x6253d9),1.45f);
}
/* A document with a live cubic segment and its two control handles. */
static void drawing(Ink bg){
 for(int i=44;i>0;i--){
  float ratio=(float)i/44;
  oval(312,153,229*ratio,70*ratio,mixInk(bg,TONE(0x353058,0xdfdbff),(1-ratio)*(1-ratio)));
 }
 for(int j=-4;j<=4;j++)for(int i=-16;i<=16;i++){
  float a=1-(float)i*i/264-(float)j*j/18;
  if(a>0)dot(312+14*i,154+14*j,.85f,mixInk(bg,TONE(0x514d6d,0xb9b6dc),a*.9));
 }
 rr(276,126,57,65,6,TONE(0x202034,0xe3e1fa),TONE(0x444162,0xc8c3ec),1);
 rr(283,119,57,66,6,TONE(0x26263e,0xedebff),TONE(0x615b90,0xaca3e6),1);
 grad(291,112,55,67,6,TONE(0x484567,0xffffff),TONE(0x292840,0xf2f1ff),TONE(0xb1ace7,0x9083db));
 for(int y=123;y<179;y+=11)seg(292,y,345,y,TONE(0x4a476b,0xe6e2fa),.55f);
 for(int x=302;x<346;x+=11)seg(x,113,x,178,TONE(0x4a476b,0xe6e2fa),.55f);
 for(int i=0;i<17;i++)seg(331+i,111,347,111+i,mixInk(bg,TONE(0x353058,0xdfdbff),.21),1.6f);
 seg(331,112,346,127,TONE(0xc8c2ff,0x9584de),1.1f);
 seg(331,112,331,123,TONE(0xbcb7f1,0x9989d6),1.05f);
 bez(331,123,331,126,332,127,335,127,TONE(0xbcb7f1,0x9989d6),1.05f);
 seg(335,127,346,127,TONE(0xbcb7f1,0x9989d6),1.05f);
 seg(223,144,269,176,TONE(0x918bd3,0x9686dc),1.08f);
 seg(354,145,402,177,TONE(0x918bd3,0x9686dc),1.08f);
 dot(223,144,2.8f,TONE(0xb2a9ff,0x7663df));dot(402,177,2.8f,TONE(0xb2a9ff,0x7663df));
 bez(212,185,234,168,243,158,269,176,TONE(0x8b81ef,0x8071e9),2);
 bez(269,176,312,206,315,119,354,145,TONE(0xc1baff,0x6854d6),2.2f);
 bez(354,145,374,158.33f,396,154,412,131,TONE(0x9b90fa,0x7867de),2);
 anchor(269,176,7.3f);anchor(354,145,7.3f);
 anchor(212,185,5.6f);anchor(412,131,5.6f);
}
static void home(void){
 int active=hot(SELECT_PDF);Ink bg=active?TONE(0x1e1e28,0xf3f1ff):TONE(0x191a1e,0xf9f9fc);
 rr(24.5f,76.5f,575,248,12,bg,active?0x7769d8:TONE(0x383940,0xd8dae6),1);
 drawing(bg);
 center(L"拖入 PDF 或图片",34,221,W-68,21,620,HIGH);
 center(L"PDF  ·  PNG  ·  JPG  ·  WebP     /     每次最多 24 份",34,248,W-68,13,400,MID);
 focusRing(SELECT_PDF,221,268,182,39);
 grad(221,268,182,39,8,active?0x897cf4:0x776aef,active?0x7062df:0x6155d6,active?0xafa8ff:0x998df7);
 folderIcon(243,287.5f,0xffffff);
 label(L"选择文件",262,287,75,14,580,0xffffff);
 rr(338,277,33,20,4.3f,0x6155c3,0x988fec,.8f);
 center(L"Ctrl",338,287,33,11.5f,500,0xf0edff);
 rr(375,277,18,20,4.3f,0x6155c3,0x988fec,.8f);
 center(L"O",375,287,18,11.5f,500,0xf0edff);
 rr(24,341,304,40,8,BOARD,EDGE,1);
 const wchar_t *modes[]={L"Illustrator",L"SVG",L"PPTX"};
 const float left[]={27,154,238},width[]={127,84,87};
 for(int i=0;i<3;i++){
  int id=TO_AI+i;
  float x=left[i],w=width[i];
  focusRing(id,x,344,w,34);
  if(outputKind==i)rr(x,344,w,34,6,TONE(0x39354e,0xe8e5ff),TONE(0x575173,0xcec9fa),.9f);
  else if(hot(id))rr(x,344,w,34,6,TONE(0x2b2c33,0xedeef8),0,0);
  center(modes[i],x,361,w,13.7f,560,i==outputKind?PURPLE:MID);
 }
 focusRing(FIGURES,449,345,151,32);
 rr(460,353,16,16,4,figuresOnly?0x7464dc:BOARD,hot(FIGURES)||figuresOnly?PURPLE:LOW,1);
 if(figuresOnly)check(468,361,.9f,0xffffff,1.7f);
 label(L"只提取论文插图",486,361,114,13.4f,470,hot(FIGURES)?HIGH:MID);
}
static void busy(void){
 wchar_t s[64],t[64];swprintf(s,ARR(s),L"%d%%",percent);
 rr(24.5f,80.5f,575,295,12,TONE(0x191a1e,0xf9f9fc),TONE(0x383940,0xd8dae6),1);
 drawing(TONE(0x191a1e,0xf9f9fc));
 center(num?jobs[idx].name:L"准备图稿",64,223,W-128,18,600,HIGH);
 label(statusText,77,272,408,13.5f,450,MID);
 txt(s,485,272,62,14,600,PURPLE,RGT);
 rr(77,293,470,5,2.5f,TONE(0x363641,0xe4e5ee),0,0);
 if(percent)rr(77,293,4.7f*percent,5,2.35f,TONE(0x9386ff,0x7160e4),0,0);
 if(expected>1){
  swprintf(t,ARR(t),L"第 %d 份，共 %d 份",num?num:1,expected);
  center(t,35,331,W-70,13,500,MID);
 }else center(L"正在处理，请保持窗口打开",35,331,W-70,12.5f,400,LOW);
}
static void pageArrow(int id,float x,int enabled,int sign){
 focusRing(id,x,81,32,30);
 rr(x,81,32,30,6,enabled&&hot(id)?TONE(0x353641,0xe8e8f7):TONE(0x202126,0xfafaff),TONE(0x33343c,0xdcddeb),1);
 Ink c=enabled?HIGH:TONE(0x575965,0xa5a8b6);
 seg(x+16-2*sign,91.5f,x+16+2*sign,96,c,1.5f);
 seg(x+16+2*sign,96,x+16-2*sign,100.5f,c,1.5f);
}
static void result(void){
 Row *j=&jobs[idx];int ok=j->out[0]!=0,err=j->error[0]!=0,copy=j->mode==UNCHANGED;
 Ink c=err?AMBER:copy?PURPLE:MINT;
 const wchar_t *title=!ok?L"未生成副本":j->mode==AS_SVG?L"SVG 已导出":j->mode==AS_PPTX?L"PPTX 已导出":j->mode==VECTOR?L"轮廓合并完成":copy?L"已保留原样副本":L"常规压缩完成";
 dot(38,96,12,mixInk(PANEL,c,.13));ring(38,96,11.5f,c,1.25f);
 if(err){seg(38,90,38,97,c,1.8f);dot(38,101,1.1f,c);}
 else check(38,96,1.1f,c,1.9f);
 label(title,62,95.5f,219,20,640,HIGH);
 if(num>1){
  wchar_t s[36];swprintf(s,ARR(s),L"%d / %d",idx+1,num);
  pageArrow(PREV,477,idx>0,-1);pageArrow(NEXT,567,idx+1<num,1);
  center(s,509,96,58,13,520,MID);
 }
 label(j->name,26,132,348,13.8f,450,MID);
 txt(j->pages,380,132,218,13,450,MID,RGT);
 if(ok){
  rr(24.5f,157.5f,575,111,10,BOARD,TONE(0x34353b,0xe0e1ec),1);
  label(L"原文件",44,183,122,12.5f,450,MID);
  label(j->mode>=AS_SVG?L"导出总计":L"副本",265,183,120,12.5f,450,MID);
  label(j->input,43,220,163,25.5f,620,HIGH);
  seg(211,219,230,219,LOW,1.5f);
  seg(224,213,230,219,LOW,1.5f);seg(224,225,230,219,LOW,1.5f);
  label(j->output,264,220,184,25.5f,620,HIGH);
  Ink pct=j->delta[0]=='-'?MINT:j->delta[0]=='+'?AMBER:MID;
  rr(485,198,94,33,8,mixInk(BOARD,pct,.1),mixInk(BOARD,pct,.25),1);
  center(j->delta,485,214.5f,94,16,600,pct);
  rr(44,246,153,3,1.5f,TONE(0x595a66,0x84889b),0,0);
  rr(265,246,153,3,1.5f,TONE(0x303139,0xe4e5ed),0,0);
  rr(265,246,j->ratio<196?3:153*(j->ratio/10000.f),3,1.5f,copy?TONE(0x595a66,0x84889b):TONE(0x9d93ff,0x695add),0,0);
  label(j->desc,26,287,573,13.3f,450,HIGH);
  const wchar_t *note=hot(COMPARE)?L"在副本旁保存本地 HTML，内含原稿和副本的页面预览。":err?j->error:j->hint;
  label(note,26,309,573,12.4f,400,err?AMBER:LOW);
  action(FOLDER,24,330,148,L"打开文件夹",1);
  if(comparable(j))action(COMPARE,226,330,172,reviewBusy?L"正在生成对比页":L"对比原稿",0);
  else center(basenameOf(j->out),181,349,265,12.4f,450,LOW);
 }else{
  rr(24.5f,157.5f,575,143,10,BOARD,TONE(0x34353b,0xe0e1ec),1);
  label(L"处理提示",44,186,500,14,600,AMBER);
  wrapText(j->error,44,205,535,84,14,HIGH);
 }
 action(SELECT_PDF,456,330,144,L"返回首页",0);
}
static void helpView(void){
 label(L"导入与导出",26,95,433,20,600,HIGH);
 const wchar_t *m[]={L"Illustrator",L"SVG / PPTX",L"论文插图"};
 const wchar_t *d[]={L"打开 PDF 副本。图片先描摹为 SVG，文字转轮廓。",L"多页分存 SVG，或合成一个含原生形状的 PPTX。",L"按图注提取，需复核。选 Illustrator 会打开 SVG。"};
 Ink c[]={MINT,PURPLE,MID};
 rr(24.5f,130.5f,575,166,10,BOARD,EDGE,1);
 for(int i=0;i<3;i++){
  int y=158+55*i;dot(45,y,3,c[i]);
  label(m[i],58,y,94,14,570,HIGH);label(d[i],150,y,439,13.5f,400,MID);
  if(i!=2)seg(44,y+27.5f,580,y+27.5f,EDGE,1);
 }
 label(L"每份最多 384 MB、80 页。导出至原稿旁的 VectorTrim。",26,337,435,13.5f,450,MID);
 label(L"Ctrl + O  选择文件      ←  →  查看结果      Esc  返回",26,363,434,12.5f,400,LOW);
 action(BACK,474,330,124,L"返回",0);
}
static void linkCard(int id,float x,float w,const wchar_t *title,const wchar_t *address){
 const int active=hot(id);Ink tint=active?TONE(0xd1caff,0x4531b5):PURPLE;
 focusRing(id,x,241,w,64);
 rr(x+.5f,241.5f,w-1,63,9,active?TONE(0x282639,0xf0eeff):BOARD,active?TONE(0x7f73db,0x9183e5):TONE(0x35363c,0xdedfeb),1);
 const float u=x+28,v=273;
 rr(u-15,v-15,30,30,8,active?TONE(0x3c365e,0xded8ff):TONE(0x2a283d,0xece9ff),0,0);
 if(id==LINK_REPO){
  seg(u-4,v-4,u-4,v+4,tint,1.45f);
  bez(u-4,v+4,u-4,v,u+5,v+2,u+5,v-3.5f,tint,1.45f);
  ring(u-4,v-6,1.9f,tint,1.45f);ring(u-4,v+6,1.9f,tint,1.45f);
  ring(u+5,v-5,1.9f,tint,1.45f);
 }else{
  ring(u,v,8,tint,1.35f);
  bez(u,v-8,u-4.3f,v-6,u-4.3f,v+6,u,v+8,tint,1.15f);
  bez(u,v-8,u+4.3f,v-6,u+4.3f,v+6,u,v+8,tint,1.15f);
  seg(u-8,v,u+8,v,tint,1.1f);
 }
 label(title,x+55,263,w-93,14,570,HIGH);
 label(address,x+55,283,w-81,12.3f,430,active?tint:MID);
 float a=x+w-23;
 seg(a-4,277,a+4,269,tint,1.45f);seg(a-3,269,a+4,269,tint,1.45f);seg(a+4,269,a+4,276,tint,1.45f);
}
static void updatesView(void){
 label(L"软件更新",26,96,220,20,620,HIGH);
 txt(L"当前版本   " VT_VERSION,325,96,272,13,450,MID,RGT);
 rr(24.5f,130.5f,575,96,10,BOARD,EDGE,1);
 Ink shade=updateState==UP_FAIL?AMBER:updateState==UP_OK?MINT:PURPLE;
 dot(48,159,4,shade);
 label(updateMessage,63,159,516,15,570,shade);
 label(L"更新时校验程序并备份旧版，完成后自动重启。",44,196,532,13,440,MID);
 linkCard(LINK_REPO,24,348,L"GitHub 项目",L"github.com/popowk/PDFVectorTrim");
 linkCard(LINK_SITE,384,216,L"官方网站",L"https://tmd.pet/");
 if(upRunning)center(L"请保持窗口打开",24,349,576,13,480,MID);
 else{
  action(BACK,25,330,124,L"返回",0);
  action(updateState==UP_NEW?UP_APPLY:UP_CHECK,451,330,148,updateState==UP_NEW?L"更新并重启":L"重新检查",0);
 }
}
static void drawUI(void){
 rr(0,0,W,H,0,PANEL,0,0);header();
 if(showHelp==2)updatesView();else if(showHelp)helpView();else if(phase==HOME)home();else if(phase==BUSY)busy();else result();
 footer();
}
