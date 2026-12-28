import errno, json, math, os, shutil, stat, tempfile
from pathlib import Path

FORMATS = "mov,matroska,webm,avi,mpeg,mpegts,flv,ogg,asf,rm,dv,mxf,gxf,nut,wtv"

def finite_number(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def matroska_end(stream):
    # FFmpeg's Matroska/WebM DURATION tag describes the stream end timestamp.
    try:
        hours, minutes, seconds = stream.get("tags", {}).get("DURATION", "").split(":")
        h, m, sec = int(hours), int(minutes), float(seconds)
        if h >= 0 and 0 <= m < 60 and 0 <= sec < 60:
            return h * 3600 + m * 60 + sec
    except (TypeError, ValueError, AttributeError):
        pass
    return None


def media_span(video, audio, fmt):
    """Duration of the selected tracks, including any relative start offset."""
    origin = finite_number(fmt.get("start_time"))
    if origin is None:
        origin = 0.0
    container_duration = finite_number(fmt.get("duration"))
    is_matroska = "matroska" in fmt.get("format_name", "").split(",")
    starts, ends = [], []
    for stream in (video, audio):
        if stream is None:
            continue
        start = finite_number(stream.get("start_time"))
        if start is None:
            start = origin
        duration = finite_number(stream.get("duration"))
        if duration is not None and duration > 0:
            end = start + duration
        else:
            end = matroska_end(stream) if is_matroska else None
            if end is None or end <= start:
                if container_duration is None or container_duration <= 0:
                    raise ValueError("Unsupported duration")
                end = origin + container_duration
        if end <= start:
            raise ValueError("Unsupported duration")
        starts.append(start)
        ends.append(end)
    return max(ends) - min(starts)


def media_info(path, run):
    code, raw=run(["ffprobe","-v","error","-show_streams","-show_format",
                  "-of","json","-protocol_whitelist","file","-format_whitelist",FORMATS,str(path)],timeout=30)
    if code:
        raise ValueError("This file could not be opened as a local video.")
    try:
        info=json.loads(raw)
        video=next(s for s in info["streams"] if s["codec_type"]=="video" and not s.get("disposition",{}).get("attached_pic"))
        audio=next((s for s in info["streams"] if s["codec_type"]=="audio"),None)
        duration=media_span(video,audio,info["format"])
        if not 0 < duration <= 12 * 3600 or not math.isfinite(duration):
            raise ValueError("Unsupported duration")
        return video,audio,duration
    except (ValueError,TypeError,KeyError,StopIteration) as err:
        raise ValueError("The clip has no supported video stream or duration.") from err


def output_name(parent, stem, suffix):
    """Fit the full name in this filesystem's byte limit."""
    try:
        limit = os.pathconf(parent, "PC_NAME_MAX")
    except (OSError, ValueError):
        limit = 255
    if limit <= 0:
        limit = 255
    available = limit - len(os.fsencode(suffix))
    if available < 1:
        raise OSError("The destination filename limit is too small.")
    # Truncate at a Python character boundary, including UTF-8/surrogateescape.
    while stem and len(os.fsencode(stem)) > available:
        stem = stem[:-1]
    if not stem or stem + suffix in (".", ".."):
        stem = "file"[:available]
    return stem + suffix


def keep_original(source, result, destination, stop):
    stem=source.stem[:66].rstrip() or "Clip"
    for i in range(1,1000):
        suffix = " - Discord" + (f" ({i})" if i > 1 else "") + ".mp4"
        name = output_name(destination, stem, suffix)
        candidate=destination/name
        stop()
        try:
            os.link(result,candidate,follow_symlinks=False)
        except FileExistsError:
            continue
        except OSError as err:
            if err.errno not in (errno.EXDEV,errno.EPERM,errno.EOPNOTSUPP,errno.ENOSYS):
                raise
            try:
                fd=os.open(candidate,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            except FileExistsError:
                continue
            try:
                with os.fdopen(fd,"wb") as out, result.open("rb") as inp:
                    while block:=inp.read(1024**2):
                        stop()
                        out.write(block)
                    out.flush()
                    os.fsync(out.fileno())
            except BaseException:
                candidate.unlink(missing_ok=True)
                raise
        return candidate
    raise OSError("Too many existing Discord copies; choose a different output folder.")


def encode(source, limit_mb, destination, run, state, stop):
    if not (1 <= limit_mb <= 1000):
        raise ValueError("Choose a size limit between 1 and 1000 MB.")
    source=source.resolve(strict=True)
    if not stat.S_ISREG(source.stat().st_mode):
        raise ValueError("Choose a regular local video file.")
    destination=destination.resolve(strict=True)
    if not destination.is_dir():
        raise ValueError("The selected output folder isn’t available.")
    budget=limit_mb*1_000_000
    v,a,seconds=media_info(source,run)
    state("Preparing Discord copy…")
    with tempfile.TemporaryDirectory(prefix=".discord-clip-",dir=destination) as folder:
        work=Path(folder)
        output=work/"copy.mp4"
        total=max(0,int((budget*.94-32*1024)*8/seconds))
        audio_rate=0 if a is None else 96000 if total>=450000 else 64000 if total>=180000 else 32000
        video_rate=min(max(0,total-audio_rate),8_000_000)
        compatible=(source.suffix.lower()==".mp4" and v.get("codec_name")=="h264" and
                    v.get("pix_fmt")=="yuv420p" and (a is None or a.get("codec_name")=="aac"))
        source_size = source.stat().st_size
        remux = compatible and source_size <= budget
        if video_rate<30_000 and not remux:
            raise ValueError("That limit is too small for this duration. Choose a higher limit or a shorter clip.")
        needed = min(budget, source_size + 1024**2) if remux else budget
        if shutil.disk_usage(destination).free < needed + 8*1024**2:
            raise OSError("Not enough free space in the selected output folder.")
        if remux:
            state("Remuxing the already compatible clip…")
            code, msg=run(["ffmpeg","-v","error","-nostdin","-protocol_whitelist","file",
                    "-format_whitelist",FORMATS,"-i",str(source),"-map",f"0:{v['index']}","-map",f"0:{a['index']}" if a else "0:a:0?",
                    "-map_metadata","-1","-map_chapters","-1","-c","copy","-movflags","+faststart",str(output)],timeout=1800)
            if code:
                raise ValueError("Could not make a playable MP4 copy.")
        if not output.exists() or output.stat().st_size>budget:
            output.unlink(missing_ok=True)
            if remux and shutil.disk_usage(destination).free < budget + 8*1024**2:
                raise OSError("Not enough free space to re-encode in the selected output folder.")
            if video_rate<30_000:
                raise ValueError("Choose a slightly higher limit for this clip.")
            width,height=(1280,720) if video_rate>=1_500_000 else (960,540) if video_rate>=550_000 else (640,360) if video_rate>=180_000 else (424,240)
            ratio = f"min(1,min({width}/iw,{height}/ih))"
            # Even dimensions are required for yuv420p; never round a thin axis to zero.
            vf = f"scale=w='max(2,trunc(iw*{ratio}/2)*2)':h='max(2,trunc(ih*{ratio}/2)*2)'"
            if min(v.get("width", 2), v.get("height", 2)) == 1:
                vf = "format=yuv444p,pad=w=max(iw\\,2):h=max(ih\\,2)," + vf
            common=["ffmpeg","-v","error","-xerror","-nostdin",
                    "-protocol_whitelist","file","-format_whitelist",FORMATS,"-i",str(source),"-map",f"0:{v['index']}",
                    "-map_metadata","-1","-map_chapters","-1","-vf",vf,
                    "-c:v","libx264","-preset","fast","-threads:v","4","-pix_fmt","yuv420p"]
            for attempt in range(3):
                stop()
                rate=max(24000,int(video_rate*(.78**attempt)))
                args=common+["-b:v",str(rate),"-passlogfile",str(work/f"x264-{attempt}")]
                state("Sizing video (pass 1 of 2)…")
                code, msg=run(args+["-pass","1","-an","-f","null","/dev/null"],timeout=7200)
                if code:
                    raise ValueError("Video sizing failed; the original hasn’t been changed.")
                state("Making MP4 copy (pass 2 of 2)…")
                sounds=["-an"] if a is None else ["-map",f"0:{a['index']}","-c:a","aac","-b:a",str(audio_rate),"-ac","2"]
                code,msg=run(args+["-pass","2",*sounds,"-movflags","+faststart",str(output)],timeout=7200)
                if code or not output.is_file():
                    raise ValueError("Could not encode a playable MP4 copy.")
                if output.stat().st_size<=budget:
                    break
                output.unlink()
            if not output.exists():
                raise ValueError("A playable copy did not fit. Try a higher limit or a shorter clip.")
        out_v,out_a,out_seconds=media_info(output,run)
        if (out_v.get("codec_name")!="h264" or (a is not None and
             (out_a is None or out_a.get("codec_name")!="aac")) or
             abs(out_seconds-seconds)>max(.7,seconds*.035) or output.stat().st_size>budget):
            raise ValueError("The copy didn’t pass format, duration, or size verification.")
        state("Verifying video and audio playback…")
        stop()
        code, _ = run(["ffmpeg", "-v", "error", "-xerror", "-nostdin",
                       "-protocol_whitelist", "file", "-format_whitelist", FORMATS,
                       "-i", str(output), "-map", "0:v:0", "-map", "0:a:0?",
                       "-f", "null", "-"], timeout=7200)
        if code:
            raise ValueError("The copy contains undecodable media. The original wasn’t changed.")
        path=keep_original(source,output,destination,stop)
        size=path.stat().st_size
    return path,size


