"""PCB Editor launcher for the shared tool window."""

from pathlib import Path

from kipy import KiCad
from kipy.errors import ApiError
import wx

from via_impedance.panel import ViaImpedancePanel


class ToolsWindow(wx.Frame):
    def __init__(self, board):
        super().__init__(None, title="KiCad Tools", size=(650, 645))
        self.SetMinSize((545, 575))
        self.SetIcon(wx.Icon(str(Path(__file__).with_name("icons") / "tools-48.png"), wx.BITMAP_TYPE_PNG))

        self.tabs = wx.Notebook(self)
        self.tabs.AddPage(ViaImpedancePanel(self.tabs, board), "Via Impedance")
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(self.tabs, 1, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(layout)
        self.Centre()


def main():
    app = wx.App(False)
    try:
        board = KiCad(timeout_ms=900).get_board()
        frame = ToolsWindow(board)
    except (ApiError, OSError, ValueError) as error:
        wx.MessageBox(str(error), "KiCad Tools", wx.OK | wx.ICON_ERROR)
        return
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
