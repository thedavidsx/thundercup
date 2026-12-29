from pathlib import Path

import pytest

from videoscriptio.application.ports.media import ValidatedSource
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.media.binaries import MediaBinaries
from videoscriptio.infrastructure.media.ffmpeg_frames import parse_timeline
from videoscriptio.infrastructure.media.ffprobe import FFprobeMediaProbe
from videoscriptio.infrastructure.media.limits import MediaLimits
from videoscriptio.infrastructure.media.process import ProcessOutput

SOURCE = ValidatedSource("/x/v.mp4", "v.mp4", 10, 1)


class Runner:
    def __init__(self, stdout: str):
        self.stdout = stdout

    def run(self, command, *, timeout_s, max_output, cancellation=None):
        return ProcessOutput(self.stdout.encode(), "")


def probe(stdout: str):
    binaries = MediaBinaries(Path("/f"), Path("/p"))
    return FFprobeMediaProbe(binaries, Runner(stdout), MediaLimits()).probe(SOURCE)


def code(stdout: str) -> ErrorCode:
    with pytest.raises(VideoScriptioError) as caught:
        probe(stdout)
    return caught.value.code


def test_timeline_skips_discarded_packets_and_sorts():
    csv = b"10.066667,___\n10.000000,K__\nN/A,___\n9.900000,KD_\n10.033333,___\n"
    assert list(parse_timeline(csv, 10_000_000)) == [0, 33_333, 66_667]


def test_rotation_and_pixel_shape_define_the_visible_size():
    media = probe(
        '{"streams":[{"codec_type":"video","width":720,"height":576,'
        '"sample_aspect_ratio":"16:15","side_data_list":[{"rotation":-90}]}],'
        '"format":{"duration":"2.5","start_time":"1.4"}}'
    )
    assert (media.width, media.height, media.rotation) == (576, 768, 90)
    assert (media.duration_ms, media.origin_ms, media.has_audio) == (2500, 1400, False)


def test_cover_art_is_not_video():
    assert (
        code(
            '{"streams":[{"codec_type":"video","width":1,"height":1,"disposition":{"attached_pic":1}},'
            '{"codec_type":"audio"}],"format":{"duration":"3"}}'
        )
        is ErrorCode.MEDIA_WITHOUT_VIDEO
    )


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        ("no es json", ErrorCode.MEDIA_UNREADABLE),
        ('{"streams":[{"codec_type":"video","width":9,"height":9}],"format":{"duration":"nan"}}',
         ErrorCode.MEDIA_UNREADABLE),
        ('{"streams":[{"codec_type":"video","width":0,"height":9}],"format":{"duration":"1"}}',
         ErrorCode.MEDIA_UNREADABLE),
        ('{"streams":[{"codec_type":"video","width":90000,"height":90000}],'
         '"format":{"duration":"1"}}', ErrorCode.MEDIA_LIMIT_EXCEEDED),
        ('{"streams":[{"codec_type":"video","width":9,"height":9}],"format":{"duration":"9e9"}}',
         ErrorCode.MEDIA_LIMIT_EXCEEDED),
    ],
)  # fmt: skip
def test_incoherent_metadata_is_rejected(document, expected):
    assert code(document) is expected
