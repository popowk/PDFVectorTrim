/* Layout in device-independent pixels. All glyphs except text use native paths. */
#pragma once
#include "model.h"
#include "vtbuild.h"
#define PANEL 0x151618
#define BOARD 0x1b1c20
#define EDGE 0x303137
#define HIGH 0xf3f4f8
#define MID 0xadaeb9
#define LOW 0x9799a6
#define PURPLE 0xb2aaff
#define MINT 0x76d6af
#define AMBER 0xf0be7a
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
 seg(0,56.5f,W,56.5f,0x2a2b2f,1);
 logo(23,15,26);
 label(L"PDFVectorTrim",59,27.5f,137,17,650,HIGH);
 rr(195,18,58,20,5,0x212226,0x36373e,1);
 center(VT_VERSION,195,27.8f,58,11.8f,500,MID);
 if(phase!=BUSY){
  Ink col=(showHelp==2||hot(UP_CHECK))?PURPLE:MID;
  if(hot(UP_CHECK))rr(366,13,101,30,6,0x303037,0,0);
  seg(382,20,382,30,col,1.35f);seg(378,26,382,30,col,1.35f);
  seg(386,26,382,30,col,1.35f);seg(376,34,388,34,col,1.35f);
  label(L"检查更新",396,28,69,13,450,col);
 }
 if(hot(HELP)||showHelp==1)rr(480,13,30,30,6,0x303037,0,0);
 ring(495,28,8,hot(HELP)?HIGH:MID,1.3f);
 center(L"?",486,27.5f,18,12,600,hot(HELP)?HIGH:MID);
 seg(522,20,522,36,0x36373b,1);
 if(hot(MINI))rr(533,12,38,32,6,0x303137,0,0);
 if(hot(CLOSE_APP))rr(580,12,37,32,6,0xaf394a,0,0);
 seg(547,28,557,28,hot(MINI)?HIGH:MID,1.3f);
 seg(594,23.5f,603,32.5f,hot(CLOSE_APP)?HIGH:MID,1.3f);
 seg(603,23.5f,594,32.5f,hot(CLOSE_APP)?HIGH:MID,1.3f);
}
static void footer(void){
 seg(0,399.5f,W,399.5f,0x2a2b30,1);
 Ink c=0x9fa2b1;
 seg(25,419,32,416,c,1.25f);seg(32,416,39,419,c,1.25f);
 bez(25,419,25,426,26,429,32,432,c,1.25f);
 bez(39,419,39,426,38,429,32,432,c,1.25f);check(32,423.5f,.62f,c,1.35f);
 label(L"本机处理",47,424,62,12.5f,450,MID);dot(110,424,1.15f,0x70717e);
 label(L"保留原文件",121,424,96,12.5f,450,MID);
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
 if(id==FOLDER||(id==BACK&&showHelp==2))grad(x,y,w,39,7.5f,active?0x35363e:0x292a30,active?0x2a2b31:0x222328,0x42434b);
 else grad(x,y,w,39,7.5f,active?0x8275ef:0x766aec,active?0x7062df:0x6357d7,active?0xa69cf8:0x9289ef);
 if(fileIcon)folderIcon(x+23,y+19.5f,HIGH);
 center(name,x+(fileIcon?19:0),y+19.2f,w-(fileIcon?19:0),14,550,HIGH);
}
static void anchor(float x,float y,float a){
 rr(x-a/2,y-a/2,a,a,1.1f,0x282642,0xc0baff,1.45f);
}
/* A document with a live cubic segment and its two control handles. */
static void drawing(Ink bg){
 for(int i=44;i>0;i--){
  float ratio=(float)i/44;
  oval(312,153,229*ratio,70*ratio,mixInk(bg,0x353058,(1-ratio)*(1-ratio)));
 }
 for(int j=-4;j<=4;j++)for(int i=-16;i<=16;i++){
  float a=1-(float)i*i/264-(float)j*j/18;
  if(a>0)dot(312+14*i,154+14*j,.85f,mixInk(bg,0x514d6d,a*.9));
 }
 rr(276,126,57,65,6,0x202034,0x444162,1);
 rr(283,119,57,66,6,0x26263e,0x615b90,1);
 grad(291,112,55,67,6,0x484567,0x292840,0xb1ace7);
 for(int y=123;y<179;y+=11)seg(292,y,345,y,0x4a476b,.55f);
 for(int x=302;x<346;x+=11)seg(x,113,x,178,0x4a476b,.55f);
 for(int i=0;i<17;i++)seg(331+i,111,347,111+i,mixInk(bg,0x353058,.21),1.6f);
 seg(331,112,346,127,0xc8c2ff,1.1f);
 seg(331,112,331,123,0xbcb7f1,1.05f);
 bez(331,123,331,126,332,127,335,127,0xbcb7f1,1.05f);
 seg(335,127,346,127,0xbcb7f1,1.05f);
 seg(223,144,269,176,0x918bd3,1.08f);
 seg(354,145,402,177,0x918bd3,1.08f);
 dot(223,144,2.8f,0xb2a9ff);dot(402,177,2.8f,0xb2a9ff);
 bez(212,185,234,168,243,158,269,176,0x8b81ef,2);
 bez(269,176,312,206,315,119,354,145,0xc1baff,2.2f);
 bez(354,145,374,158.33f,396,154,412,131,0x9b90fa,2);
 anchor(269,176,7.3f);anchor(354,145,7.3f);
 anchor(212,185,5.6f);anchor(412,131,5.6f);
}
static void home(void){
 int active=hot(SELECT_PDF);Ink bg=active?0x1e1e28:0x191a1e;
 rr(24.5f,80.5f,575,295,12,bg,active?0x7769d8:0x383940,1);
 drawing(bg);
 center(L"拖入 PDF 开始优化",34,229,W-68,22,620,HIGH);
 center(L"每次最多 24 份，单个文件不超过 384 MB",34,262,W-68,13.5f,400,MID);
 focusRing(SELECT_PDF,221,297,182,40);
 grad(221,297,182,40,8,active?0x897cf4:0x776aef,active?0x7062df:0x6155d6,active?0xafa8ff:0x998df7);
 folderIcon(244,317,0xffffff);
 label(L"选择 PDF",263,316.5f,75,14.5f,580,0xffffff);
 rr(338,307,33,20,4.3f,0x6155c3,0x988fec,.8f);
 center(L"Ctrl",338,317,33,11.5f,500,0xf0edff);
 rr(375,307,18,20,4.3f,0x6155c3,0x988fec,.8f);
 center(L"O",375,317,18,11.5f,500,0xf0edff);
}
static void busy(void){
 wchar_t s[64],t[64];swprintf(s,ARR(s),L"%d%%",percent);
 rr(24.5f,80.5f,575,295,12,0x191a1e,0x383940,1);
 drawing(0x191a1e);
 center(num?jobs[idx].name:L"准备 PDF",64,223,W-128,18,600,HIGH);
 label(statusText,77,272,408,13.5f,450,MID);
 txt(s,485,272,62,14,600,PURPLE,RGT);
 rr(77,293,470,5,2.5f,0x363641,0,0);
 if(percent)rr(77,293,4.7f*percent,5,2.35f,0x9386ff,0,0);
 if(expected>1){
  swprintf(t,ARR(t),L"第 %d 份，共 %d 份",num?num:1,expected);
  center(t,35,331,W-70,13,500,MID);
 }else center(L"正在处理，请保持窗口打开",35,331,W-70,12.5f,400,LOW);
}
static void pageArrow(int id,float x,int enabled,int sign){
 focusRing(id,x,81,32,30);
 rr(x,81,32,30,6,enabled&&hot(id)?0x353641:0x202126,0x33343c,1);
 Ink c=enabled?HIGH:0x575965;
 seg(x+16-2*sign,91.5f,x+16+2*sign,96,c,1.5f);
 seg(x+16+2*sign,96,x+16-2*sign,100.5f,c,1.5f);
}
static void result(void){
 Row *j=&jobs[idx];int ok=j->out[0]!=0,err=j->error[0]!=0,copy=j->mode==UNCHANGED;
 Ink c=err?AMBER:copy?PURPLE:MINT;
 const wchar_t *title=!ok?L"未生成副本":j->mode==VECTOR?L"轮廓合并完成":copy?L"已保留原样副本":L"常规压缩完成";
 dot(38,96,12,mixInk(PANEL,c,.13));ring(38,96,11.5f,c,1.25f);
 if(err){seg(38,90,38,97,c,1.8f);dot(38,101,1.1f,c);}
 else check(38,96,1.1f,c,1.9f);
 label(title,62,95.5f,219,20,640,HIGH);
 if(num>1){
  wchar_t s[36];swprintf(s,ARR(s),L"%d / %d",idx+1,num);
  pageArrow(PREV,477,idx>0,-1);pageArrow(NEXT,567,idx+1<num,1);
  center(s,509,96,58,13,520,MID);
 }
 label(j->name,26,132,497,13.8f,450,MID);
 txt(j->pages,528,132,70,13,450,MID,RGT);
 if(ok){
  rr(24.5f,157.5f,575,111,10,BOARD,0x34353b,1);
  label(L"原文件",44,183,122,12.5f,450,MID);
  label(L"副本",265,183,120,12.5f,450,MID);
  label(j->input,43,220,163,25.5f,620,HIGH);
  seg(211,219,230,219,LOW,1.5f);
  seg(224,213,230,219,LOW,1.5f);seg(224,225,230,219,LOW,1.5f);
  label(j->output,264,220,184,25.5f,620,HIGH);
  Ink pct=j->delta[0]=='-'?MINT:j->delta[0]=='+'?AMBER:MID;
  rr(485,198,94,33,8,mixInk(BOARD,pct,.1),mixInk(BOARD,pct,.25),1);
  center(j->delta,485,214.5f,94,16,600,pct);
  rr(44,246,153,3,1.5f,0x595a66,0,0);
  rr(265,246,153,3,1.5f,0x303139,0,0);
  rr(265,246,j->ratio<196?3:153*(j->ratio/10000.f),3,1.5f,copy?0x595a66:0x9d93ff,0,0);
  label(j->desc,26,287,573,13.3f,450,HIGH);
  label(j->hint,26,309,573,12.4f,400,LOW);
  action(FOLDER,24,330,148,L"打开文件夹",1);
  if(err)wrapText(j->error,191,331,249,50,12.5f,AMBER);
  else center(basenameOf(j->out),181,349,265,12.4f,450,LOW);
 }else{
  rr(24.5f,157.5f,575,143,10,BOARD,0x34353b,1);
  label(L"处理提示",44,186,500,14,600,AMBER);
  wrapText(j->error,44,205,535,84,14,HIGH);
 }
 action(SELECT_PDF,456,330,144,ok?L"继续选择":L"重新选择",0);
}
static void helpView(void){
 label(L"如何处理 PDF",26,95,433,20,600,HIGH);
 const wchar_t *m[]={L"轮廓合并",L"常规压缩",L"原样副本"};
 const wchar_t *d[]={L"合并成对的填充与描边，保留曲线形状和控制手柄。",L"压缩绘图指令，不减少路径，编辑速度可能不变。",L"遇到特殊结构或未通过校验时，保留原有内容。"};
 Ink c[]={MINT,PURPLE,MID};
 rr(24.5f,130.5f,575,166,10,BOARD,EDGE,1);
 for(int i=0;i<3;i++){
  int y=158+55*i;dot(45,y,3,c[i]);
  label(m[i],58,y,94,14,570,HIGH);label(d[i],150,y,439,13.5f,400,MID);
  if(i!=2)seg(44,y+27.5f,580,y+27.5f,EDGE,1);
 }
 label(L"副本默认保存在原稿旁的 VectorTrim 文件夹。",26,337,435,13.5f,450,MID);
 label(L"Ctrl + O  选择文件      ←  →  查看结果      Esc  返回",26,363,434,12.5f,400,LOW);
 action(BACK,474,330,124,L"返回",0);
}
static void linkCard(int id,float x,float w,const wchar_t *title,const wchar_t *address){
 const int active=hot(id);Ink tint=active?0xd1caff:PURPLE;
 focusRing(id,x,241,w,64);
 rr(x+.5f,241.5f,w-1,63,9,active?0x282639:BOARD,active?0x7f73db:0x35363c,1);
 const float u=x+28,v=273;
 rr(u-15,v-15,30,30,8,active?0x3c365e:0x2a283d,0,0);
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
