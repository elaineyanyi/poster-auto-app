import io
import os
from typing import Tuple, List

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageStat

try:
    from rembg import remove
    REMBG_AVAILABLE = True
except Exception:
    REMBG_AVAILABLE = False


# =========================
# 1. 页面配置
# =========================

st.set_page_config(
    page_title="海报自动替换工具",
    page_icon="🖼️",
    layout="wide"
)

BASE_W = 1131
BASE_H = 2048
TEMPLATE_PATH = "template/poster_template.jpg"


# =========================
# 2. 字体工具
# =========================

def find_font() -> str:
    possible_fonts = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
    ]

    for font_path in possible_fonts:
        if os.path.exists(font_path):
            return font_path

    return ""


FONT_PATH = find_font()


def get_font(size: int):
    if FONT_PATH:
        return ImageFont.truetype(FONT_PATH, size)
    return ImageFont.load_default()


# =========================
# 3. 坐标缩放工具
# =========================

def scale_box(box: Tuple[int, int, int, int], w: int, h: int) -> Tuple[int, int, int, int]:
    x1, y1, x2, y2 = box
    return (
        int(x1 * w / BASE_W),
        int(y1 * h / BASE_H),
        int(x2 * w / BASE_W),
        int(y2 * h / BASE_H),
    )


def scale_value(value: int, w: int) -> int:
    return max(1, int(value * w / BASE_W))

def get_average_hex_color(image: Image.Image, sample_box: Tuple[int, int, int, int], w: int, h: int) -> str:
    """
    从原海报某个区域取平均颜色，返回十六进制颜色。
    sample_box 用的是原图坐标系（1131 x 2048）。
    """
    x1, y1, x2, y2 = scale_box(sample_box, w, h)
    crop = image.crop((x1, y1, x2, y2)).convert("RGB")
    stat = ImageStat.Stat(crop)
    r, g, b = [int(v) for v in stat.mean]
    return f"#{r:02X}{g:02X}{b:02X}"

# =========================
# 4. 文字工具
# =========================

def split_text_by_width(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> List[str]:
    lines = []
    current = ""

    for char in text:
        test = current + char
        bbox = draw.textbbox((0, 0), test, font=font)
        test_width = bbox[2] - bbox[0]

        if test_width <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = char

    if current:
        lines.append(current)

    return lines


def draw_text_box(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: Tuple[int, int, int, int],
    font_size: int,
    fill: str,
    line_spacing: int = 8,
    align: str = "left",
    max_lines: int | None = None,
    stroke_width: int = 0
):
    font = get_font(font_size)
    x1, y1, x2, y2 = box
    max_width = x2 - x1

    lines = split_text_by_width(draw, text, font, max_width)

    if max_lines is not None:
        lines = lines[:max_lines]

    y = y1
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]

        if align == "center":
            x = x1 + (max_width - line_width) // 2
        else:
            x = x1

        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=fill
        )
        y += font_size + line_spacing


def draw_text_box_autofit(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: Tuple[int, int, int, int],
    max_font_size: int,
    min_font_size: int,
    fill: str,
    line_spacing: int = 8,
    align: str = "left",
    max_lines: int = 4,
    stroke_width: int = 0,
    vertical_align: str = "top"
):
    x1, y1, x2, y2 = box
    max_width = x2 - x1
    max_height = y2 - y1

    chosen_size = min_font_size
    chosen_lines = [text]

    for size in range(max_font_size, min_font_size - 1, -2):
        font = get_font(size)
        lines = split_text_by_width(draw, text, font, max_width)

        if len(lines) > max_lines:
            continue

        total_height = len(lines) * size + (len(lines) - 1) * line_spacing

        if total_height <= max_height:
            chosen_size = size
            chosen_lines = lines
            break

    font = get_font(chosen_size)
    total_height = len(chosen_lines) * chosen_size + (len(chosen_lines) - 1) * line_spacing

    if vertical_align == "center":
        y = y1 + (max_height - total_height) // 2
    else:
        y = y1

    for line in chosen_lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]

        if align == "center":
            x = x1 + (max_width - line_width) // 2
        else:
            x = x1

        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=fill
        )
        y += chosen_size + line_spacing


# =========================
# 5. 图片处理工具
# =========================

def open_uploaded_image(uploaded_file) -> Image.Image:
    return Image.open(uploaded_file).convert("RGBA")


def remove_background(image: Image.Image) -> Image.Image:
    if not REMBG_AVAILABLE:
        return image.convert("RGBA")

    output = remove(image)

    if isinstance(output, Image.Image):
        return output.convert("RGBA")

    return Image.open(io.BytesIO(output)).convert("RGBA")

def trim_alpha_edges(image: Image.Image, alpha_threshold: int = 30) -> Image.Image:
    """
    裁掉抠图后四周多余的透明/半透明边。
    重点解决：人物底部看起来没有真正贴到底边的问题。
    """
    img = image.convert("RGBA")
    alpha = img.getchannel("A")

    # 只保留 alpha 大于阈值的区域
    mask = alpha.point(lambda p: 255 if p > alpha_threshold else 0)
    bbox = mask.getbbox()

    if bbox:
        img = img.crop(bbox)

    return img

def fit_image_to_box(
    image: Image.Image,
    box: Tuple[int, int, int, int],
    align_bottom: bool = True
) -> Tuple[Image.Image, Tuple[int, int]]:
    x1, y1, x2, y2 = box
    target_w = x2 - x1
    target_h = y2 - y1

    img = image.copy().convert("RGBA")
    w, h = img.size

    scale = min(target_w / w, target_h / h)
    new_w = int(w * scale)
    new_h = int(h * scale)

    img = img.resize((new_w, new_h), Image.LANCZOS)

    paste_x = x1 + (target_w - new_w) // 2

    if align_bottom:
        paste_y = y2 - new_h
    else:
        paste_y = y1 + (target_h - new_h) // 2

    return img, (paste_x, paste_y)


def crop_wechat_qr(image: Image.Image) -> Image.Image:
    img = image.convert("RGBA")
    w, h = img.size

    if h > w * 1.15:
        side = int(w * 0.72)
        cx = w // 2
        cy = int(h * 0.55)

        left = max(0, cx - side // 2)
        top = max(0, cy - side // 2)
        right = min(w, left + side)
        bottom = min(h, top + side)

        return img.crop((left, top, right, bottom))

    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2

    return img.crop((left, top, left + side, top + side))


def paste_image_in_box(
    base: Image.Image,
    image: Image.Image,
    box: Tuple[int, int, int, int],
    align_bottom: bool = False
):
    fitted, pos = fit_image_to_box(image, box, align_bottom=align_bottom)
    base.alpha_composite(fitted, pos)


# =========================
# 6. 海报生成主函数
# =========================

def generate_poster(
    template_img: Image.Image,
    period: str,
    series: str,
    title: str,
    speaker_name: str,
    speaker_title: str,
    speaker_intro: str,
    outline1: str,
    outline2: str,
    outline3: str,
    time_text: str,
    location_text: str,
    portrait_img: Image.Image,
    qr_left_img: Image.Image,
    qr_right_img: Image.Image,
    use_cutout: bool,
    align_y: int,
    portrait_x: int,
    portrait_w: int,
    portrait_h: int,
    portrait_scale_percent: int,
    portrait_bottom_offset: int,
):
    original = template_img.convert("RGBA")
    base = original.copy()
    w, h = base.size
    draw = ImageDraw.Draw(base)

    # 颜色
    bg_color = get_average_hex_color(
        original,
        sample_box=(10, 1880, 70, 2025),
        w=w,
        h=h
    )
    portrait_bg = "#CFE2FF"
    orange = "#FF9A2E"
    blue = "#2F73F6"
    dark = "#1E1E26"
    white = "#FFFFFF"
    gray = "#666666"

    # 统一对齐线
    ALIGN_Y = align_y

    # =========================
    # A. 清理旧内容 / 重画底色块
    # =========================

    # 1. 期数
    draw.rectangle(scale_box((922, 70, 1086, 136), w, h), fill=bg_color)

    # 2. 左上橙色标签
    draw.rectangle(scale_box((88, 175, 580, 262), w, h), fill=orange)

    # 3. 大标题区域
    draw.rectangle(scale_box((84, 285, 1120, 600), w, h), fill=bg_color)

    # 4. 人物区域旧图遮盖
    # 下边界也用 ALIGN_Y，防止人物底部和内容大纲之间产生空隙
    draw.rectangle(scale_box((92, 555, 585, ALIGN_Y), w, h), fill=bg_color)
    draw.rectangle(scale_box((92, 690, 565, ALIGN_Y), w, h), fill=portrait_bg)

    # 5. 人物介绍橙色框
    # 这里最后一个值用 ALIGN_Y，和蓝色框上边界齐平
    draw.rectangle(scale_box((565, 780, 1015, ALIGN_Y), w, h), fill=orange)

    # 6. 内容大纲蓝色框
    # 这里第二个值用 ALIGN_Y，和橙色框下边界齐平
    draw.rectangle(scale_box((78, ALIGN_Y, 1040, 1486), w, h), fill=blue)

    # 7. 时间地点区域
    draw.rectangle(scale_box((165, 1790, 770, 1975), w, h), fill=bg_color)

    # 8. 二维码区域
    draw.rectangle(scale_box((730, 1768, 1082, 2020), w, h), fill=bg_color)

    # =========================
    # B. 写入文字
    # =========================

    # 1. 期数
    draw_text_box(
        draw,
        period,
        scale_box((942, 82, 1074, 126), w, h),
        scale_value(34, w),
        "#3A82D8",
        align="center",
        max_lines=1
    )

    # 2. 左上标签
    draw_text_box(
        draw,
        series,
        scale_box((120, 193, 560, 252), w, h),
        scale_value(43, w),
        white,
        max_lines=1,
        stroke_width=1
    )

    # 3. 大标题：自动换行 + 自动缩小
    draw_text_box_autofit(
        draw,
        title,
        scale_box((84, 300, 1085, 668), w, h),
        max_font_size=98,
        min_font_size=70,
        fill=dark,
        line_spacing=8,
        align="left",
        max_lines=4,
        stroke_width=1,
        vertical_align="center"
    )

    # 4. 人物信息
    draw_text_box(
        draw,
        speaker_name,
        scale_box((595, 820, 980, 882), w, h),
        scale_value(50, w),
        white,
        max_lines=1,
        stroke_width=1
    )

    draw_text_box(
        draw,
        speaker_title,
        scale_box((595, 900, 980, 952), w, h),
        scale_value(32, w),
        white,
        max_lines=1,
        stroke_width=0
    )

    draw_text_box(
        draw,
        speaker_intro,
        scale_box((595, 970, 982, ALIGN_Y - 20), w, h),
        scale_value(30, w),
        white,
        line_spacing=8,
        max_lines=5,
        stroke_width=0
    )

    # 5. 内容大纲文字
    outline_font_size = scale_value(40, w)
    outline_x1, outline_y1, outline_x2, outline_y2 = scale_box(
        (118, ALIGN_Y + 45, 995, 1505), w, h
    )

    outline_items = [outline1, outline2, outline3]
    current_y = outline_y1

    for item in outline_items:
        if item.strip():
            draw_text_box(
                draw,
                "•  " + item.strip(),
                (outline_x1, current_y, outline_x2, current_y + scale_value(60, w)),
                outline_font_size,
                white,
                max_lines=1,
                stroke_width=0
            )
            current_y += scale_value(68, w)

    # 6. 时间地点
    draw_text_box(
        draw,
        time_text,
        scale_box((185, 1815, 748, 1875), w, h),
        scale_value(39, w),
        "#111111",
        max_lines=1
    )

    draw_text_box(
        draw,
        location_text,
        scale_box((185, 1900, 770, 1960), w, h),
        scale_value(39, w),
        "#111111",
        max_lines=1
    )
    # =========================
    # C. 处理人物照片
    # =========================

    if use_cutout:
        portrait = remove_background(portrait_img)
        portrait = trim_alpha_edges(portrait, alpha_threshold=45)
    else:
        portrait = portrait_img.convert("RGBA")

    portrait_bottom_y = ALIGN_Y + portrait_bottom_offset
    portrait_top_y = portrait_bottom_y - portrait_h

    px1, py1, px2, py2 = scale_box(
        (
            portrait_x,
            portrait_top_y,
            portrait_x + portrait_w,
            portrait_bottom_y
        ),
        w,
        h
    )

    portrait_box = (px1, py1, px2, py2)

    fitted_portrait, pos = fit_image_to_box(portrait, portrait_box, align_bottom=True)

    fw, fh = fitted_portrait.size

    extra_portrait_scale = 1.18
    final_scale = extra_portrait_scale * portrait_scale_percent / 100

    new_fw = int(fw * final_scale)
    new_fh = int(fh * final_scale)

    fitted_portrait = fitted_portrait.resize((new_fw, new_fh), Image.LANCZOS)

    # 再裁一次透明边
    fitted_portrait = trim_alpha_edges(fitted_portrait, alpha_threshold=45)

    # 如果底部还是有平直黑边/白边，就改这个数字
    bottom_crop = 25
    fw2, fh2 = fitted_portrait.size
    if fh2 > bottom_crop:
        fitted_portrait = fitted_portrait.crop((0, 0, fw2, fh2 - bottom_crop))

    # 裁完以后重新取尺寸，保证底边仍然固定
    new_fw, new_fh = fitted_portrait.size

    box_center_x = (px1 + px2) // 2
    box_bottom_y = py2

    pos = (
        box_center_x - new_fw // 2,
        box_bottom_y - new_fh
    )

    base.alpha_composite(fitted_portrait, pos)
    
    # =========================
    # D. “内容大纲”橙色标签
    # 注意：它在人物之后画，所以会压在人物前面。
    # 下边界也用 ALIGN_Y，与人物介绍框、人物底边、蓝色框上边界齐平。
    # =========================

    outline_label_x1 = 72
    outline_label_y1 = ALIGN_Y - 86
    outline_label_x2 = 360
    outline_label_y2 = ALIGN_Y

    draw.rectangle(
        scale_box((outline_label_x1, outline_label_y1, outline_label_x2, outline_label_y2), w, h),
        fill=orange
    )

    draw_text_box(
        draw,
        "内容大纲",
        scale_box((118, ALIGN_Y - 62, 318, ALIGN_Y - 7), w, h),
        scale_value(44, w),
        white,
        max_lines=1,
        stroke_width=1
    )

    # =========================
    # E. 二维码
    # =========================

    qr_left = crop_wechat_qr(qr_left_img)
    qr_right = crop_wechat_qr(qr_right_img)

    paste_image_in_box(
        base,
        qr_left,
        scale_box((758, 1785, 905, 1932), w, h),
        align_bottom=False
    )

    paste_image_in_box(
        base,
        qr_right,
        scale_box((918, 1785, 1065, 1932), w, h),
        align_bottom=False
    )

    draw_text_box(
        draw,
        "扫码进群",
        scale_box((735, 1962, 902, 2006), w, h),
        scale_value(20, w),
        gray,
        align="center",
        max_lines=1,
        stroke_width=0
    )

    draw_text_box(
        draw,
        "扫码观看",
        scale_box((900, 1962, 1075, 2006), w, h),
        scale_value(20, w),
        gray,
        align="center",
        max_lines=1,
        stroke_width=0
    )

    return base.convert("RGB")


# =========================
# 7. Streamlit 页面
# =========================

st.title("海报自动替换工具")
st.write("上传人物照片和二维码，填写内容后，一键生成新版海报。")

left_col, right_col = st.columns([1, 1])

with left_col:
    st.subheader("1. 上传图片")

    template_upload = st.file_uploader(
        "上传原始海报模板。如果不上传，会读取 template/poster_template.jpg",
        type=["jpg", "jpeg", "png"]
    )

    portrait_upload = st.file_uploader(
        "上传人物照片",
        type=["jpg", "jpeg", "png"]
    )

    qr_left_upload = st.file_uploader(
        "上传左侧二维码",
        type=["jpg", "jpeg", "png"]
    )

    qr_right_upload = st.file_uploader(
        "上传右侧二维码。如果两个一样，可以也上传同一张",
        type=["jpg", "jpeg", "png"]
    )

    st.subheader("2. 填写文字")

    period = st.text_input("期数", value="第76期")
    series = st.text_input("左上橙色标签", value="尝试系列第三讲")
    title = st.text_area("主标题", value="如何用AI技术快速或自动更换", height=90)

    speaker_name = st.text_input("讲师姓名", value="陈彦燚")
    speaker_title = st.text_input("讲师职位", value="国金证券实习生")
    speaker_intro = st.text_area("讲师简介", value="主要负责做不同的AI尝试", height=90)

    outline1 = st.text_input("内容大纲 1", value="内容1")
    outline2 = st.text_input("内容大纲 2", value="内容2")
    outline3 = st.text_input("内容大纲 3", value="内容3")

    time_text = st.text_input("时间", value="6月15日（周一）16:00～17:00")
    location_text = st.text_input("地点", value="腾讯会议&锦绣申江603")

with right_col:
    st.subheader("3. 人物照片微调")

    st.write("只调整人物照片大小，不改变背景框、不改变下边界。")

    portrait_scale_percent = st.slider("人物照片缩放比例", 60, 180, 108)

    # 下面这些参数固定，不再显示在 localhost 页面里
    use_cutout = True
    align_y = 1200
    portrait_x = 118
    portrait_w = 438
    portrait_h = 560
    portrait_bottom_offset = 0

    generate_button = st.button("生成海报", type="primary")


# =========================
# 8. 点击生成
# =========================

if generate_button:
    if template_upload is not None:
        template_img = open_uploaded_image(template_upload)
    else:
        if not os.path.exists(TEMPLATE_PATH):
            st.error("没有找到 template/poster_template.jpg。请把原海报放到 template 文件夹里，或者在页面上传模板。")
            st.stop()

        template_img = Image.open(TEMPLATE_PATH).convert("RGBA")

    if portrait_upload is None:
        st.error("请上传人物照片。")
        st.stop()

    if qr_left_upload is None:
        st.error("请上传左侧二维码。")
        st.stop()

    if qr_right_upload is None:
        st.warning("你没有上传右侧二维码，系统会使用左侧二维码。")
        qr_right_upload = qr_left_upload

    portrait_img = open_uploaded_image(portrait_upload)
    qr_left_img = open_uploaded_image(qr_left_upload)
    qr_right_img = open_uploaded_image(qr_right_upload)

    with st.spinner("正在生成海报，请稍等..."):
        result = generate_poster(
            template_img=template_img,
            period=period,
            series=series,
            title=title,
            speaker_name=speaker_name,
            speaker_title=speaker_title,
            speaker_intro=speaker_intro,
            outline1=outline1,
            outline2=outline2,
            outline3=outline3,
            time_text=time_text,
            location_text=location_text,
            portrait_img=portrait_img,
            qr_left_img=qr_left_img,
            qr_right_img=qr_right_img,
            use_cutout=use_cutout,
            align_y=align_y,
            portrait_x=portrait_x,
            portrait_w=portrait_w,
            portrait_h=portrait_h,
            portrait_scale_percent=portrait_scale_percent,
            portrait_bottom_offset=portrait_bottom_offset,
        )

    st.success("生成成功！")

    st.subheader("预览")
    st.image(result, use_container_width=True)

    output = io.BytesIO()
    result.save(output, format="PNG")
    output.seek(0)

    st.download_button(
        label="下载新版海报 PNG",
        data=output,
        file_name="新版海报.png",
        mime="image/png"
    )