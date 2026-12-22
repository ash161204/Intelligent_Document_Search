"""Builds data/samples/aquaspin-as-700.pdf: a manual for a made-up washing machine, used as a sample and by the tests.

    python data/make_sample_manual.py
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK, BLUE = colors.HexColor("#1d2733"), colors.HexColor("#1f5fa8")
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK, alignment=TA_LEFT, spaceAfter=5)
STEP = ParagraphStyle("step", parent=BODY, leftIndent=14, firstLineIndent=-14)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21, spaceAfter=9, textColor=BLUE)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=8, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11, spaceAfter=0)


class Washer(Flowable):
    """Front view with numbered parts."""

    def __init__(self):
        super().__init__()  # sets the size to 0, so the real size has to come after it
        self.width, self.height = 100 * mm, 80 * mm

    def draw(self):
        c = self.canv
        c.setStrokeColor(INK)
        c.setLineWidth(1.4)
        c.roundRect(25 * mm, 4 * mm, 50 * mm, 70 * mm, 6)
        c.line(25 * mm, 62 * mm, 75 * mm, 62 * mm)
        c.rect(28 * mm, 64.5 * mm, 14 * mm, 7 * mm)
        c.circle(52 * mm, 68 * mm, 3 * mm)
        c.rect(60 * mm, 65 * mm, 12 * mm, 6 * mm)
        c.circle(50 * mm, 37 * mm, 18 * mm)
        c.circle(50 * mm, 37 * mm, 13 * mm)
        c.rect(61 * mm, 7 * mm, 10 * mm, 8 * mm)
        for n, (x, y, tx, ty) in enumerate([(28, 68, 12, 68), (52, 71, 52, 80), (72, 68, 88, 68), (68, 37, 88, 37), (71, 11, 88, 11)], 1):
            c.setStrokeColor(BLUE)
            c.setLineWidth(0.8)
            c.line(x * mm, y * mm, tx * mm, min(ty, 76) * mm)
            c.setFillColor(BLUE)
            c.circle(tx * mm, min(ty, 76) * mm, 2.8 * mm, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 9)
            c.drawCentredString(tx * mm, min(ty, 76) * mm - 3, str(n))


def grid(rows, widths):
    t = Table([[Paragraph(str(c), CELL) for c in r] for r in rows], colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#b9c4d0")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def steps(*items):
    return [Paragraph(f"{i}. {text}", STEP) for i, text in enumerate(items, 1)]


def p(text, style=BODY):
    return Paragraph(text, style)


STORY = [
    p("AquaSpin AS-700", ParagraphStyle("t", parent=H1, fontSize=26, leading=32)),
    p("Front-loading washing machine, 7 kg"),
    p("User manual", H2),
    Spacer(1, 6 * mm), Washer(), Spacer(1, 6 * mm),
    p("AquaSpin is a made-up product. This manual was written as sample content for TechFix."),
    PageBreak(),

    p("Safety information", H1),
    p("Read this page before using the machine. Always switch the machine off and unplug it before cleaning it or opening the drain filter."),
    p("Electrical safety", H2),
    p("Connect the machine to an earthed socket of its own. Do not use an extension lead. Do not touch the plug with wet hands. Never remove the back panel: the parts behind it can hold an electric charge even when unplugged. Repairs behind the panel must be done by a qualified technician."),
    p("Hot water", H2),
    p("Water from a 60 or 90 degree programme can scald. Let the machine cool for at least one hour before you open the drain filter."),
    p("Children and pets", H2),
    p("Look inside the drum before every wash. Switch on the child lock if children can reach the controls."),
    PageBreak(),

    p("Parts and controls", H1), Washer(),
    grid([["No.", "Part", "What it does"], ["1", "Detergent drawer", "Holds detergent and fabric softener"],
          ["2", "Programme dial", "Turns the machine on and selects a programme"],
          ["3", "Display", "Shows the time left and error codes"],
          ["4", "Door", "Locks during a wash"], ["5", "Service flap", "Covers the drain filter and the emergency hose"]], [12, 38, 62]),
    PageBreak(),

    p("Installation", H1),
    p("Remove the transport bolts", H2),
    p("Four bolts hold the drum still during delivery. Remove all four with a 10 mm spanner before the first wash and close the holes with the plastic caps. Running the machine with the bolts in place causes violent shaking and damages the drum."),
    p("Level the machine", H2),
    p("Stand the machine on a hard, flat floor. Turn the front feet until the machine no longer rocks, then tighten the lock nut on each foot against the cabinet."),
    p("Connect the drain hose", H2),
    p("Hang the end of the drain hose between 60 cm and 100 cm above the floor. If it is lower, water runs out during the wash. If it is higher, the pump cannot empty the drum."),
    PageBreak(),

    p("Washing", H1),
    *steps("Sort the laundry and empty all pockets.", "Load the drum. Leave a hand's width free at the top.",
           "Put detergent in compartment II. Put softener in the compartment marked with a flower.",
           "Turn the dial to a programme.", "Press Start. The door locks with a click."),
    p("Programmes", H2),
    grid([["Programme", "Temperature", "Maximum load", "Time"], ["Cotton", "20 to 90 C", "7 kg", "2 h 40 min"],
          ["Everyday", "30 to 40 C", "4 kg", "1 h 10 min"], ["Delicates", "30 C", "2 kg", "50 min"],
          ["Quick 15", "30 C", "1.5 kg", "15 min"], ["Drum clean", "90 C", "Empty", "1 h 45 min"]], [30, 30, 28, 24]),
    p("Child lock", H2),
    p("Hold the Temp and Spin buttons together for three seconds. A key symbol appears on the display. Do the same again to unlock the controls."),
    PageBreak(),

    p("Cleaning and care", H1),
    p("Clean the drain filter every two months", H2),
    *steps("Switch the machine off, unplug it and let the water cool.", "Open the service flap at the bottom right and put a flat tray under it.",
           "Pull out the emergency hose, remove its stopper and let the water run out.",
           "Turn the filter anticlockwise and pull it out.", "Rinse the filter. Remove coins, hair and lint from the opening.",
           "Screw the filter back in until it stops, and close the flap."),
    p("Clean the detergent drawer", H2),
    p("Press the tab marked PUSH, pull the drawer out and rinse it under warm water."),
    p("Prevent bad smells", H2),
    p("Leave the door slightly open after a wash. Wipe the rubber door seal dry. Run the Drum clean programme once a month without laundry."),
    PageBreak(),

    p("Troubleshooting", H1),
    p("Water stays in the drum", H2),
    p("The machine does not drain when the filter is blocked or the drain hose is bent."),
    *steps("Check that the drain hose is not bent or squashed behind the machine.", "Clean the drain filter. See page 6.",
           "Check that the end of the hose is no higher than 100 cm.", "Select Spin only and press Start."),
    p("If water is still in the drum, the pump may be faulty. Call a technician."),
    p("The machine shakes or is very loud", H2),
    p("Check that the transport bolts were removed and that all four feet touch the floor. A single heavy item, such as a bath mat, cannot be balanced: add a few towels."),
    p("The door does not open", H2),
    p("Wait two minutes after the end of the programme until the lock clicks. The door stays locked while there is water in the drum. Drain the water first."),
    p("The machine does not start", H2),
    p("Close the door firmly, check the socket with another device, and check that the child lock is off."),
    PageBreak(),

    p("Error codes", H1),
    grid([["Code", "Meaning", "What to do"], ["E10", "No water coming in", "Open the tap. Straighten the inlet hose and clean its mesh filter."],
          ["E20", "Water is not draining", "Clean the drain filter and check the drain hose."],
          ["E30", "Door not locked", "Close the door again. Remove clothing caught in the seal."],
          ["E40", "Drum not balanced", "Spread the laundry out, or add or remove items."],
          ["E50", "Water leak detected in the base", "Close the tap, unplug the machine and call a technician."]], [14, 38, 60]),
    p("Reset after an error", H2),
    p("Fix the cause, turn the dial to Off for ten seconds and start the programme again. If the same code returns three times, call a technician."),
    p("Technical data", H2),
    grid([["Item", "Value"], ["Power supply", "230 V, 50 Hz, 10 A"], ["Water pressure", "0.5 to 8 bar"], ["Highest spin speed", "1200 rpm"],
          ["Size (H x W x D)", "85 x 60 x 52 cm"], ["Weight", "64 kg"]], [45, 67]),
]


def page_number(canvas, doc):
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(INK)
    canvas.drawCentredString(A5[0] / 2, 8 * mm, str(doc.page))


if __name__ == "__main__":
    out = Path(__file__).with_name("samples") / "aquaspin-as-700.pdf"
    SimpleDocTemplate(str(out), pagesize=A5, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=15 * mm, bottomMargin=16 * mm,
                      title="AquaSpin AS-700 washing machine", author="TechFix sample", invariant=1).build(
        STORY, onFirstPage=page_number, onLaterPages=page_number)
    print(out)
