/* Test keyboard navigation, click regions and the worker/UI message protocol. */
#include <assert.h>
#include "../app/model.h"
int main(void){
 assert(W==624&&H==400&&hit(260,H-1)==NONE);
 assert(!wcscmp(VT_TITLE,L"PDFVectorTrim"));
 assert(!wcscmp(VT_EDITION,L"许乘凤专用版"));
 assert(phase==HOME&&hit(313,195)==SELECT_PDF&&hit(318,320)==SELECT_PDF);
 assert(hit(495,27)==HELP&&hit(599,29)==CLOSE_APP&&hit(550,30)==MINI);
 assert(tabNext(0)==SELECT_PDF);
 focusId=SELECT_PDF;assert(tabNext(0)==TO_AI);
 assert(hit(88,360)==TO_AI&&hit(176,360)==TO_SVG&&hit(265,360)==TO_PPTX);
 assert(hit(480,360)==FIGURES&&outputKind==0&&!figuresOnly);
 focusId=FIGURES;assert(tabNext(0)==UP_CHECK);
 startJob(3);
 assert(hit(318,320)==NONE&&hit(145,350)==NONE&&tabNext(0)==HELP);
 receive('F',L"volcano.pdf");receive('P',L"69 核对文字");
 assert(percent==69&&!wcscmp(statusText,L"核对文字"));
 receive('O',L"C:\\art\\volcano-VT.pdf");
 receive('K',L"vector");receive('S',L"25.87 MB");receive('T',L"311 KB");
 receive('G',L"118");receive('R',L"-98.8%");receive('A',L"sent");
 receive('F',L"problem.pdf");receive('E',L"文件已加密");
 receive('F',L"draw.pdf");receive('K',L"compressed");receive('O',L"D:\\draw-VT.pdf");receive('V',L"3 页");
 finishJob(1);
 assert(num==3&&idx==1&&phase==DONE&&jobs[idx].error[0]);
 assert(!jobs[idx].out[0]&&hit(62,350)==NONE&&hit(524,350)==SELECT_PDF);
 assert(hit(490,98)==PREV&&hit(572,95)==NEXT);
 idx=0;assert(hit(490,98)==NONE&&hit(581,95)==NEXT&&hit(62,350)==FOLDER);
 receive('I',L"orig.pdf");
 receive('X',L"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef 123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0");
 assert(hit(300,350)==COMPARE);
 reviewBusy=1;assert(!hit(300,350)&&!hit(572,95)&&!tabNext(0));reviewBusy=0;
 receive('X',L"bad");assert(hit(300,350)==NONE);
 assert(!wcscmp(basenameOf(jobs[idx].out),L"volcano-VT.pdf"));
 assert(jobs[idx].sent&&jobs[idx].mode==VECTOR&&jobs[idx].ratio==118);
 idx=2;assert(jobs[idx].mode==COMPRESSED&&!jobs[idx].sent&&!jobs[idx].error[0]);
 assert(hit(490,98)==PREV&&hit(582,95)==NONE);
 showHelp=1;assert(hit(540,350)==BACK&&hit(490,98)==NONE&&tabNext(0)==BACK);
 startJob(1);receive('E',L"安装组件失败");finishJob(1);
 assert(!showHelp&&num==1&&!jobs[0].out[0]&&jobs[0].error[0]);
 startJob(1);receive('F',L"map.pdf");receive('O',L"map-VT-copy.pdf");
 receive('K',L"copy");receive('E',L"未找到 Illustrator");finishJob(1);
 assert(jobs[0].mode==UNCHANGED&&jobs[0].error[0]&&!jobs[0].sent&&hit(130,350)==FOLDER);
 startJob(2);receive('F',L"1.pdf");receive('O',L"out.pdf");finishJob(1);
 assert(num==2&&idx==1&&jobs[1].error[0]);
 startJob(MAX_JOB);
 for(int i=0;i<MAX_JOB;i++){
  receive('F',L"test.pdf");receive('K',L"copy");receive('O',L"copy.pdf");receive('A',L"sent");
 }
 receive('F',L"overflow.pdf");finishJob(0);
 assert(num==MAX_JOB&&!wcscmp(jobs[num-1].name,L"test.pdf")&&jobs[0].sent);
 assert(focusId==0&&percent==0&&expected==24);
 assert(hit(404,30)==UP_CHECK);
 updateStart(0);
 assert(showHelp==2&&upRunning&&hit(470,350)==NONE&&tabNext(0)==LINK_REPO);
 assert(hit(24,241)==LINK_REPO&&hit(371,304)==LINK_REPO&&hit(378,275)==NONE);
 assert(hit(384,241)==LINK_SITE&&hit(599,304)==LINK_SITE&&hit(600,305)==NONE);
 assert(!wcscmp(linkURL(LINK_REPO),L"https://github.com/popowk/PDFVectorTrim"));
 assert(!wcscmp(linkURL(LINK_SITE),L"https://tmd.pet/")&&!linkURL(UP_APPLY));
 focusId=LINK_REPO;assert(tabNext(0)==LINK_SITE);
 focusId=LINK_SITE;assert(tabNext(0)==LINK_REPO);focusId=0;
 updateEvent('u',L"1.1.0 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef 31337000");
 updateEnd();
 assert(updateState==UP_NEW&&hit(475,340)==UP_APPLY&&hit(46,339)==BACK);
 updateStart(1);updateEvent('e',L"拒绝更新");updateEnd();
 assert(updateState==UP_FAIL&&hit(475,340)==UP_CHECK);
 assert(hit(88,265)==LINK_REPO&&hit(573,276)==LINK_SITE);
 updateStart(0);updateEvent('u',L"1 bad");updateEnd();
 assert(updateState==UP_FAIL);
 updateStart(0);updateEvent('d',L"已是最新");updateEnd();
 assert(updateState==UP_OK&&hit(475,340)==UP_CHECK);
 assert(hit(60,273)==LINK_REPO&&hit(500,273)==LINK_SITE);
 showHelp=0;assert(hit(60,273)!=LINK_REPO&&hit(500,273)!=LINK_SITE);
 puts("Window state, event protocol, error recovery, help, keys, 24-file batch passed.");
 return 0;
}
