"""Draw a section through the via barrels and measured plane openings."""

import wx


class ViaProfileWindow(wx.Frame):
    def __init__(self, parent, profile):
        super().__init__(parent, title="Via Profile", size=parent.FromDIP((790, 575)))
        self.SetMinSize(self.FromDIP((640, 400)))
        panel = wx.Panel(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        direction = "Board X section" if len(profile.vias) == 1 else "Section through both via centers"
        heading = wx.StaticText(panel, label=direction)
        heading.SetFont(heading.GetFont().Bold())
        layout.Add(heading, 0, wx.LEFT | wx.TOP, self.FromDIP(16))
        names = "  /  ".join(f"{via.name} (⌀{via.drill_mm:.3f} mm drill)" for via in profile.vias)
        layout.Add(wx.StaticText(panel, label=names), 0, wx.LEFT | wx.TOP, self.FromDIP(16))
        canvas = ProfileCanvas(panel, profile)
        layout.Add(canvas, 1, wx.EXPAND | wx.ALL, self.FromDIP(12))
        note = wx.StaticText(panel, label="Last calculation · Independent horizontal and depth scales · Schematic barrel walls")
        note.Wrap(self.FromDIP(600))
        layout.Add(note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, self.FromDIP(16))
        panel.SetSizer(layout)
        self.canvas = canvas
        self.CentreOnParent()


class ProfileCanvas(wx.ScrolledWindow):
    def __init__(self, parent, profile):
        super().__init__(parent, style=wx.VSCROLL | wx.BORDER_SIMPLE)
        self.profile = profile
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetScrollRate(0, self.FromDIP(16))
        self.Bind(wx.EVT_SIZE, self.on_size)
        self.Bind(wx.EVT_PAINT, self.on_paint)

    def on_size(self, event):
        width, height = self.GetClientSize()
        self.SetVirtualSize((width, max(height, self.FromDIP(70 + 57 * len(self.profile.layers)))))
        self.Refresh()
        event.Skip()

    def on_paint(self, _event):
        dc = wx.PaintDC(self)
        self.PrepareDC(dc)
        width, height = self.GetVirtualSize()
        draw_profile(dc, self.profile, width, height, self.FromDIP(100) / 100)


def draw_profile(dc, profile, width, height, scale=1):
    """Draw on either a buffered paint DC or a bitmap DC."""
    page = wx.Colour("#fbfaf6")
    ink = wx.Colour("#24373d")
    muted = wx.Colour("#4e6267")
    guide = wx.Colour("#a4b2a8")
    trace = wx.Colour("#ce742d")
    copper = wx.Colour("#975425")
    laminate = wx.Colour("#e8ecda")
    laminate_alt = wx.Colour("#d9e4cf")
    dc.SetBackground(wx.Brush(page))
    dc.Clear()
    if width < 350 * scale or height < 120 * scale:
        return

    left = 30 * scale
    right = width - 284 * scale
    top = 33 * scale
    bottom = height - 39 * scale
    opening_edges = [edge for layer in profile.layers for gap in layer.gaps_mm for edge in gap]
    pad_edges = [via.center_mm + sign * via.pad_mm / 2 for via in profile.vias for sign in (-1, 1)]
    x_min, x_max = min(opening_edges + pad_edges), max(opening_edges + pad_edges)
    margin = max(0.15, (x_max - x_min) * 0.17)
    x_min, x_max = x_min - margin, x_max + margin

    def x(value):
        return left + (right - left) * (value - x_min) / (x_max - x_min)

    def y(value):
        return top + (bottom - top) * value / profile.board_thickness_mm

    def rectangle(x1, y1, x2, y2, color):
        dc.SetPen(wx.TRANSPARENT_PEN)
        dc.SetBrush(wx.Brush(color))
        dc.DrawRectangle(round(x1), round(y1), max(1, round(x2 - x1)), max(1, round(y2 - y1)))

    def line(x1, y1, x2, y2, color):
        dc.SetPen(wx.Pen(color, max(1, round(scale))))
        dc.DrawLine(round(x1), round(y1), round(x2), round(y2))

    rectangle(left, top, right, bottom, laminate)
    for index, (start, end) in enumerate(profile.dielectric_bands_mm):
        tone = laminate_alt if index % 2 == 0 else laminate
        rectangle(left, y(start), right, y(end), tone)

    for layer in profile.layers:
        center = y(layer.depth_mm)
        half = max(1.5 * scale, (y(layer.thickness_mm) - y(0)) / 2)
        if layer.gaps_mm:
            cursor = x_min
            for start, end in sorted(layer.gaps_mm):
                if start > cursor:
                    rectangle(x(cursor), center - half, x(start), center + half, copper)
                cursor = max(cursor, end)
            if cursor < x_max:
                rectangle(x(cursor), center - half, x(x_max), center + half, copper)
        else:
            line(left, center, right, center, guide)
        for index in layer.land_indexes:
            via = profile.vias[index]
            rim = via.pad_mm / 2
            rectangle(x(via.center_mm - rim), center - half, x(via.center_mm + rim), center + half,
                      trace if layer.signal_role else copper)

    for via in profile.vias:
        rim = via.drill_mm / 2
        inner_left, inner_right = x(via.center_mm - rim), x(via.center_mm + rim)
        wall = min(3.5 * scale, max(1.6 * scale, (inner_right - inner_left) * 0.1))
        rectangle(inner_left - wall, y(via.top_mm), inner_right + wall, y(via.bottom_mm), copper)
        rectangle(inner_left, y(via.top_mm), inner_right, y(via.bottom_mm), page)

    line(left, top, left, bottom, guide)
    line(right, top, right, bottom, guide)
    dc.SetTextForeground(muted)
    dc.SetFont(wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT))
    dc.DrawText(f"{profile.board_thickness_mm:.3f} mm copper stackup", round(left), round(bottom + 13 * scale))

    layer_rows = []
    spacing = 47 * scale
    for layer in profile.layers:
        target = y(layer.depth_mm)
        layer_rows.append(max(target, layer_rows[-1] + spacing) if layer_rows else target)
    for index in range(len(layer_rows) - 1, -1, -1):
        ceiling = bottom if index == len(layer_rows) - 1 else layer_rows[index + 1] - spacing
        layer_rows[index] = min(ceiling, layer_rows[index])

    label_x = right + 31 * scale
    caption = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    heading = caption.Bold()
    for layer, row in zip(profile.layers, layer_rows):
        center = y(layer.depth_mm)
        line(right, center, right + 11 * scale, center, guide)
        line(right + 11 * scale, center, label_x - 8 * scale, row, guide)
        dc.SetFont(heading)
        dc.SetTextForeground(ink)
        dc.SetClippingRegion(round(label_x), round(row - 21 * scale), round(width - label_x - 6 * scale), round(55 * scale))
        dc.DrawText(layer.name, round(label_x), round(row - 19 * scale))
        dc.SetFont(caption)
        dc.SetTextForeground(muted)
        detail = " · ".join(filter(None, (layer.signal_role, layer.reference_role, layer.plane_net)))
        if detail:
            dc.DrawText(detail, round(label_x), round(row - 2 * scale))
        if layer.gaps_mm:
            widths = " / ".join(f"{end - start:.3f}" for start, end in layer.gaps_mm)
            dc.DrawText(f"Antipad {widths} mm in section", round(label_x), round(row + 15 * scale))
        dc.DestroyClippingRegion()
