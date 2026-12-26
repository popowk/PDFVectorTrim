#pragma once
#include <objidl.h>
#include <gdiplus.h>
#include <dwmapi.h>
#include "model.h"
static GpGraphics *gc;
static GpFontFamily *chinese,*latin,*semibold;
static ULONG_PTR token;
static void family(const wchar_t *name,GpFontFamily **f){
 if(GdipCreateFontFamilyFromName(name,NULL,f)!=Ok)GdipGetGenericFontFamilySansSerif(f);
}
static int initGfx(void){
 GdiplusStartupInput options={1,NULL,FALSE,FALSE};
 if(GdiplusStartup(&token,&options,NULL)!=Ok)return 0;
 family(L"Microsoft YaHei UI",&chinese);
 family(L"Segoe UI",&latin);
 family(L"Segoe UI Semibold",&semibold);
 return 1;
}
static void closeGfx(void){
 if(chinese)GdipDeleteFontFamily(chinese);
 if(latin)GdipDeleteFontFamily(latin);
 if(semibold)GdipDeleteFontFamily(semibold);
 GdiplusShutdown(token);
}
static ARGB rgbOpaque(Ink ink){return 0xff000000u|ink;}
static GpSolidFill *solid(Ink ink){
 GpSolidFill *b=NULL;GdipCreateSolidFill(rgbOpaque(ink),&b);return b;
}
static GpPen *makePen(Ink col,float wt){
 GpPen *p=NULL;GdipCreatePen1(rgbOpaque(col),wt,UnitWorld,&p);
 GdipSetPenStartCap(p,LineCapRound);GdipSetPenEndCap(p,LineCapRound);return p;
}
static void oval(float x,float y,float rx,float ry,Ink c){
 GpSolidFill *b=solid(c);
 GdipFillEllipse(gc,(GpBrush*)b,x-rx,y-ry,2*rx,2*ry);
 GdipDeleteBrush((GpBrush*)b);
}
static void dot(float x,float y,float r,Ink c){oval(x,y,r,r,c);}
static void ring(float x,float y,float r,Ink c,float w){
 GpPen *p=makePen(c,w);GdipDrawEllipse(gc,p,x-r,y-r,2*r,2*r);GdipDeletePen(p);
}
static void seg(float x,float y,float u,float v,Ink c,float w){
 GpPen *p=makePen(c,w);GdipDrawLine(gc,p,x,y,u,v);GdipDeletePen(p);
}
static void bez(float x,float y,float a,float b,float d,float e,float u,float v,Ink c,float w){
 GpPen *p=makePen(c,w);GdipDrawBezier(gc,p,x,y,a,b,d,e,u,v);GdipDeletePen(p);
}
static GpPath *roundPath(float x,float y,float w,float h,float r){
 GpPath *p=NULL;GdipCreatePath(FillModeWinding,&p);
 if(!r){GdipAddPathRectangle(p,x,y,w,h);return p;}
 float d=2*r;if(d>w)d=w;if(d>h)d=h;
 GdipAddPathArc(p,x,y,d,d,180,90);
 GdipAddPathArc(p,x+w-d,y,d,d,270,90);
 GdipAddPathArc(p,x+w-d,y+h-d,d,d,0,90);
 GdipAddPathArc(p,x,y+h-d,d,d,90,90);
 GdipClosePathFigure(p);return p;
}
static void edgePath(GpPath *p,Ink c,float wt){
 if(c&&wt){GpPen *s=makePen(c,wt);GdipDrawPath(gc,s,p);GdipDeletePen(s);}
 GdipDeletePath(p);
}
static void rr(float x,float y,float w,float h,float r,Ink bg,Ink edge,float wt){
 GpPath *p=roundPath(x,y,w,h,r);
 if(bg){
  GpSolidFill *b=solid(bg);GdipFillPath(gc,(GpBrush*)b,p);GdipDeleteBrush((GpBrush*)b);
 }
 edgePath(p,edge,wt);
}
static void grad(float x,float y,float w,float h,float r,Ink top,Ink bottom,Ink edge){
 GpLineGradient *fill=NULL;GpPointF a={x,y},b={x,y+h};
 GpPath *p=roundPath(x,y,w,h,r);
 if(GdipCreateLineBrush(&a,&b,rgbOpaque(top),rgbOpaque(bottom),WrapModeTileFlipY,&fill)==Ok){
  GdipFillPath(gc,(GpBrush*)fill,p);GdipDeleteBrush((GpBrush*)fill);
 }
 edgePath(p,edge,1);
}
static void paintText(const wchar_t *s,float x,float y,float w,float h,float size,int wt,Ink c,int align,int wrap){
 if(!*s)return;
 int cjk=0;for(const wchar_t *k=s;*k;k++)if(*k>=0x2e80){cjk=1;break;}
 GpFontFamily *ff=cjk?chinese:wt>=500?semibold:latin;
 int style=((cjk&&wt>=570)||(!cjk&&wt>=620))?FontStyleBold:FontStyleRegular;
 if(!cjk&&style==FontStyleBold)ff=latin;
 GpFont *f=NULL;
 if(GdipCreateFont(ff,size,style,UnitPixel,&f)!=Ok&&GdipCreateFont(latin,size,FontStyleRegular,UnitPixel,&f)!=Ok)return;
 GpStringFormat *format=NULL;
 GdipCreateStringFormat(wrap?0:StringFormatFlagsNoWrap,0,&format);
 GdipSetStringFormatAlign(format,(StringAlignment)align);
 GdipSetStringFormatLineAlign(format,wrap?StringAlignmentNear:StringAlignmentCenter);
 GdipSetStringFormatTrimming(format,StringTrimmingEllipsisCharacter);
 GpRectF q={x-size*.12f,y,w+size*.24f,h};
 GpSolidFill *color=solid(c);
 GdipDrawString(gc,s,-1,f,&q,format,(GpBrush*)color);
 GdipDeleteBrush((GpBrush*)color);GdipDeleteStringFormat(format);GdipDeleteFont(f);
}
static void txt(const wchar_t *s,float x,float y,float w,float size,int wt,Ink c,int align){
 paintText(s,x,y-size*1.05f,w,size*2.1f,size,wt,c,align,0);
}
static void wrapText(const wchar_t *s,float x,float y,float w,float h,float size,Ink c){
 paintText(s,x,y,w,h,size,400,c,0,1);
}
#include "view.h"
static void paintUI(HDC dc,int dpi){
 if(GdipCreateFromHDC(dc,&gc)!=Ok)return;
 GdipGraphicsClear(gc,rgbOpaque(PANEL));GdipSetPageUnit(gc,UnitPixel);
 GdipScaleWorldTransform(gc,dpi/96.f,dpi/96.f,MatrixOrderPrepend);
 GdipSetSmoothingMode(gc,SmoothingModeAntiAlias);
 GdipSetPixelOffsetMode(gc,PixelOffsetModeHalf);
 GdipSetTextRenderingHint(gc,TextRenderingHintAntiAliasGridFit);
 drawUI();
 GdipDeleteGraphics(gc);gc=NULL;
}
