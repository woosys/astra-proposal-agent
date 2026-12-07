"""HWPX 양식 원본 채우기.

HWPX는 한글 문서의 개방형 형식(OWPML)으로, XML 파일을 묶은 zip이다. 기관 양식을 한글에서 열어
본문이 들어갈 칸에 {{필드}}를 적어 저장하면, 이 모듈이 표·칸·문단 스타일은 그대로 두고 그 자리의
글자만 바꾼다. 'mimetype' 파일은 압축하지 않고 맨 앞에 두는 규칙을 지킨다.
"""
from __future__ import annotations

import re
import zipfile
from xml.sax.saxutils import escape

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_\-가-힣]+)\s*\}\}")


def placeholders(path: str) -> list[str]:
    found = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.startswith("Contents/section") and name.endswith(".xml"):
                found += PLACEHOLDER.findall(z.read(name).decode("utf-8"))
    return sorted(set(found))


def fill(template: str, values: dict[str, str], out: str) -> list[str]:
    """{{key}}를 값으로 바꾼 새 HWPX를 쓴다. 채우지 못한 자리 이름을 돌려준다."""
    missing = []

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key in values:
            return escape(values[key])
        missing.append(key)
        return m.group(0)

    with zipfile.ZipFile(template) as zin, zipfile.ZipFile(out, "w") as zout:
        names = zin.namelist()
        order = (["mimetype"] if "mimetype" in names else []) + [n for n in names if n != "mimetype"]
        for name in order:
            data = zin.read(name)
            if name == "mimetype":
                zout.writestr(zipfile.ZipInfo("mimetype"), data, compress_type=zipfile.ZIP_STORED)
                continue
            if name.startswith("Contents/section") and name.endswith(".xml"):
                data = PLACEHOLDER.sub(sub, data.decode("utf-8")).encode("utf-8")
            zout.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    return sorted(set(missing))


def make_demo_template(path: str, fields: list[tuple[str, str]]) -> None:
    """시연용 단순 패키지를 만든다. (제목, 필드키) 목록마다 제목 문단과 {{필드키}} 문단을 둔다.

    실제 기관 양식이 아니라 채우기 흐름을 보여 주는 구조 예시다. 정식 양식은 한글에서 만든
    기관 HWPX에 {{필드}}를 적어 쓴다.
    """
    paras = []
    for title, key in fields:
        paras.append(f'<hp:p><hp:run><hp:t>{escape(title)}</hp:t></hp:run></hp:p>')
        paras.append(f'<hp:p><hp:run><hp:t>{{{{{key}}}}}</hp:t></hp:run></hp:p>')
    section = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
               'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">' + "".join(paras) + "</hs:sec>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/section0.xml", section, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("README.txt", "TEAM 아스트라 시연용 단순 패키지 (정식 기관 양식 아님)", compress_type=zipfile.ZIP_DEFLATED)


def read_text(path: str) -> str:
    """채운 결과 확인용: section XML의 글자만 이어 붙인다."""
    out = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if n.startswith("Contents/section")):
            xml = z.read(name).decode("utf-8")
            out += [re.sub(r"<[^>]+>", "", t) for t in re.findall(r"<hp:t>(.*?)</hp:t>", xml, re.S)]
    return "\n".join(out)
