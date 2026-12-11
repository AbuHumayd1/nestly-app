"""Shared Nestly A4 document renderer. Never accepts user-supplied markup."""
from io import BytesIO
from xml.sax.saxutils import escape
from decimal import Decimal
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from django.http import HttpResponse
from django.utils import timezone
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

ASSETS=Path(__file__).resolve().parent/'assets'
for weight in ('Regular','Bold','Heavy'):
    pdfmetrics.registerFont(TTFont('Lato-'+weight,str(ASSETS/'fonts'/('Lato-'+weight+'.ttf'))))
pdfmetrics.registerFontFamily('Lato-Regular',normal='Lato-Regular',bold='Lato-Bold',italic='Lato-Regular',boldItalic='Lato-Bold')
LOGO=ImageReader(str(ASSETS/'nestly-logo.png'))

BLUE=colors.HexColor("#321B48")
INK=colors.HexColor("#211B25")
MIST=colors.HexColor("#FAF6F0")
LILAC=colors.HexColor("#E5D4F3")
PEACH=colors.HexColor("#FF9855")

def money(kobo):
    # ISO currency label avoids missing Naira glyphs in embedded base fonts.
    return f"NGN {Decimal(kobo)/100:,.2f}"

def pdf_document(title,reference,metadata,headers,rows,total=None,note="",verification=None,compact=False):
    output=BytesIO()
    doc=SimpleDocTemplate(output,pagesize=A4,rightMargin=42,leftMargin=42,topMargin=104,bottomMargin=62,title=title,author="Nestly")
    body=ParagraphStyle("body",fontName="Lato-Regular",fontSize=8 if compact else 9,leading=11 if compact else 13,textColor=INK,splitLongWords=True)
    heading=ParagraphStyle("heading",parent=body,fontName="Lato-Heavy",fontSize=24,leading=29,textColor=BLUE)
    small=ParagraphStyle("small",parent=body,fontSize=8,leading=11)
    white=ParagraphStyle("white",parent=body,fontName="Lato-Bold",textColor=colors.white)
    def p(value,style=body):
        return Paragraph(escape(str(value)),style)
    def frame(canvas,document):
        w,h=A4
        logo_w,logo_h=LOGO.getSize()
        canvas.drawImage(LOGO,42,h-69,width=164,height=164*logo_h/logo_w,mask='auto')
        canvas.setFillColor(INK)
        canvas.setFont("Lato-Regular",9)
        canvas.drawString(42,h-82,"A little closer to home.")
        canvas.setStrokeColor(LILAC)
        canvas.line(42,h-88,w-42,h-88)
        canvas.line(42,45,w-42,45)
        canvas.setFont("Lato-Regular",8)
        canvas.drawString(42,30,"Nestly | TEST ENVIRONMENT - simulation only")
        canvas.drawRightString(w-42,30,f"Page {document.page}")
    story=[p(title,heading),Spacer(1,8),p(reference),Spacer(1,14)]
    meta=Table([[p(k,small),p(v)] for k,v in metadata],colWidths=[120,doc.width-120],hAlign="LEFT")
    meta.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),MIST),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)]))
    story.extend([meta,Spacer(1,18)])
    widths=[doc.width*.46]+[doc.width*.54/(len(headers)-1)]*(len(headers)-1) if len(headers)>1 else [doc.width]
    if compact and len(headers)==4:widths=[doc.width*w for w in (.40,.22,.22,.16)]
    table=Table([[p(h,white) for h in headers]]+[[p(cell) for cell in row] for row in rows],colWidths=widths,repeatRows=1,hAlign="LEFT")
    padding=6 if compact else 9
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),BLUE),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,MIST]),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),padding),("BOTTOMPADDING",(0,0),(-1,-1),padding),("LINEBELOW",(0,-1),(-1,-1),.5,LILAC)]))
    story.extend([table,Spacer(1,14)])
    if total:
        total_style=ParagraphStyle("total",parent=body,fontName="Lato-Bold",fontSize=17,leading=22,textColor=BLUE)
        panel=Table([[p(total[0]),p(total[1],total_style)]],colWidths=[doc.width*.55,doc.width*.45])
        panel.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),MIST),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),12),("BOTTOMPADDING",(0,0),(-1,-1),12)]))
        story.extend([panel,Spacer(1,12)])
    if verification:
        qr=QrCodeWidget(verification)
        x0,y0,x1,y1=qr.getBounds()
        drawing=Drawing(70,70,transform=[70/(x1-x0),0,0,70/(y1-y0),0,0])
        drawing.add(qr)
        story.extend([Table([[drawing,p("Scan to verify the document reference. Authentication may be required.",small)]],colWidths=[86,doc.width-86],hAlign="LEFT"),Spacer(1,8)])
    if note:story.append(p(note,small))
    story.extend([Spacer(1,8),p("Thank you for choosing Nestly.",small)])
    doc.build(story,onFirstPage=frame,onLaterPages=frame)
    response=HttpResponse(output.getvalue(),content_type="application/pdf")
    response["Content-Disposition"]=f'attachment; filename="{reference}.pdf"'
    response["Cache-Control"]="private, no-store"
    response["X-Content-Type-Options"]="nosniff"
    return response

def date(value):
    return timezone.localtime(value).strftime("%d %b %Y, %H:%M WAT") if value else "Not recorded"
