#!/usr/bin/env python3
"""Dolphin's single-file entry point for the local Discord clip encoder."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import signal
from encoder import encode

def downloads():
    try:
        raw = subprocess.check_output(["xdg-user-dir", "DOWNLOAD"], timeout=5)
        # Strip only the helper's line terminator, not bytes in the path itself.
        candidate = Path(os.fsdecode(raw[:-1] if raw.endswith(b"\n") else raw))
        if (candidate.is_absolute() and candidate.resolve() != Path.home().resolve()
                and (not candidate.exists() or candidate.is_dir())):
            return candidate
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass
    return Path.home() / "Downloads"


class Cancelled(Exception):
    pass


def display_text(text):
    return str(text).encode("utf-8", "replace").decode("utf-8")


def worker(source, cap, *, structured=False):
    def interrupted(*_):
        raise Cancelled("Cancelled. The original wasn’t changed.")
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    def run(args, timeout):
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace") as p:
            try:
                output, _ = p.communicate(timeout=timeout)
            except BaseException:
                p.kill()
                p.wait()
                raise
            return p.returncode, output
    try:
        dest=downloads()
        dest.mkdir(parents=True, exist_ok=True)
        path, size=encode(Path(source), int(cap), dest, run, lambda _: None, lambda: None)
        label = f"Saved {display_text(path.name)} ({size / 1_000_000:.2f} MB)"
        print(json.dumps({"message": label, "folder": str(path.parent)}) if structured else label)
        return 0
    except (Cancelled, OSError, ValueError, subprocess.SubprocessError) as err:
        label = display_text(err)
        print(json.dumps({"message": label}) if structured else label)
        return 1


def command(source, size):
    return [sys.executable, str(Path(__file__).resolve()), "--encode-json", str(source), str(size)]


def choose(source):
    dialog=Gtk.Dialog(title="Make Discord-Ready Clip")
    dialog.set_default_size(365,-1)
    dialog.add_buttons("Cancel",Gtk.ResponseType.CANCEL,"Make MP4",Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    column=dialog.get_content_area()
    column.set_border_width(14)
    column.set_spacing(12)
    name=Gtk.Label(label=display_text(Path(source).name),xalign=0)
    name.set_line_wrap(True)
    name.set_max_width_chars(44)
    column.pack_start(name,False,False,0)
    row=Gtk.Box(spacing=8)
    row.pack_start(Gtk.Label(label="Maximum size (MB)",xalign=0),True,True,0)
    size=Gtk.SpinButton.new_with_range(1,1000,1)
    size.set_value(20)
    size.set_activates_default(True)
    row.pack_end(size,False,False,0)
    column.pack_start(row,False,False,0)
    hint=Gtk.Label(label="Saves a separate MP4 in Downloads.",xalign=0)
    column.pack_start(hint,False,False,0)
    dialog.show_all()
    response=dialog.run()
    value=size.get_value_as_int()
    dialog.destroy()
    if response==Gtk.ResponseType.OK:
        return value
    return None


def message(text):
    box=Gtk.MessageDialog(message_type=Gtk.MessageType.INFO,buttons=Gtk.ButtonsType.OK,
                          text=display_text(text))
    box.run()
    box.destroy()


def run_clip(args):
    p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,text=True,errors="replace",start_new_session=True)
    folder = None
    dialog=Gtk.Dialog(title="Making a Discord-Ready Clip")
    dialog.set_default_size(385,-1)
    cancel=dialog.add_button("Cancel",Gtk.ResponseType.CANCEL)
    close=dialog.add_button("Close",Gtk.ResponseType.CLOSE)
    close.set_no_show_all(True)
    reveal=dialog.add_button("Open Downloads",Gtk.ResponseType.APPLY)
    reveal.set_no_show_all(True)
    column=dialog.get_content_area()
    column.set_border_width(14)
    column.set_spacing(10)
    spinner=Gtk.Spinner()
    spinner.start()
    column.pack_start(spinner,False,False,0)
    status=Gtk.Label(label="Preparing your clip…",xalign=0)
    status.set_line_wrap(True)
    status.set_max_width_chars(44)
    column.pack_start(status,False,False,0)
    def respond(_dialog,response):
        if p.poll() is None:
            p.terminate()
            cancel.set_sensitive(False)
            status.set_text("Stopping…")
        elif response==Gtk.ResponseType.APPLY:
            if folder is not None:
                try:
                    subprocess.Popen(["xdg-open", folder], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
                except OSError:
                    status.set_text("Couldn’t open the output folder. The clip was saved.")
                    return
            dialog.destroy()
        else:
            dialog.destroy()
    def delete(_dialog,_event):
        respond(dialog,Gtk.ResponseType.CLOSE)
        return True
    def poll():
        nonlocal folder
        if p.poll() is None:
            return GLib.SOURCE_CONTINUE
        out,_=p.communicate()
        try:
            result = json.loads(out.strip())
            label = result["message"]
            if not isinstance(label, str):
                raise ValueError("Invalid worker response")
            path = result.get("folder")
            if p.returncode == 0 and isinstance(path, str) and Path(path).is_absolute():
                folder = path
        except (ValueError, TypeError, KeyError):
            label = "Could not make a clip."
        status.set_text(label)
        spinner.stop()
        spinner.hide()
        cancel.hide()
        close.show()
        if folder is not None:
            reveal.show()
        return GLib.SOURCE_REMOVE
    dialog.connect("response",respond)
    dialog.connect("delete-event",delete)
    dialog.connect("destroy",lambda *_:Gtk.main_quit())
    dialog.show_all()
    GLib.timeout_add(260,poll)
    Gtk.main()


if __name__=="__main__":
    args=sys.argv[1:]
    if len(args)==3 and args[0] in ("--encode", "--encode-json"):
        raise SystemExit(worker(args[1],args[2],structured=args[0]=="--encode-json"))
    import gi
    gi.require_version("Gtk","3.0")
    from gi.repository import GLib, Gtk
    if len(args)!=1:
        message("Select one video in Dolphin.")
        raise SystemExit(1)
    try:
        if not stat.S_ISREG(Path(args[0]).stat().st_mode):
            raise ValueError("Choose one local video file.")
        cap=choose(args[0])
        if cap is not None:
            run_clip(command(args[0],cap))
    except (OSError,ValueError) as err:
        message(str(err))
