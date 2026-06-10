# spatial-split

iPhoneで撮影した空間ビデオ（Spatial Video / MV-HEVC）を、CLIで左右の目の映像に分離するツール＆ライブラリです。

## 必要要件

- Python 3.10+
- **ffmpeg 6.1+** （MV-HEVCマルチビュー対応が必要）

macOSでは Homebrew でインストールできます:

```bash
brew install ffmpeg
```

## インストール

```bash
pip install -e .
```

## 使い方

### 左右分離

```bash
spatial-split IMG_0855.MOV
# => IMG_0855_left.mp4 , IMG_0855_right.mp4 , IMG_0855_sbs.mp4
```

### 個別に指定

```bash
spatial-split IMG_0855.MOV -l left.mp4 -r right.mp4
```

### Side-by-Side 出力

```bash
spatial-split IMG_0855.MOV -s output_sbs.mp4
```

- デフォルトでは左右それぞれ半分の幅に縮小して結合します（最終解像度は元と同じ）
- `--full-sbs` を付けると元の幅のまま横に並べます（幅が2倍になります）

```bash
spatial-split IMG_0855.MOV -s output_full.mp4 --full-sbs
```

### 動画情報を確認

```bash
spatial-split IMG_0855.MOV --info
```

### エンコーディング調整

```bash
# 高画質に再エンコード
spatial-split IMG_0855.MOV --crf 18 --preset slow

# コーデックコピー（再エンコードなし）
spatial-split IMG_0855.MOV --codec copy

# 音声なし
spatial-split IMG_0855.MOV --no-audio
```

## Python ライブラリとして使う

```python
from spatial_split import split_spatial_video, create_side_by_side, get_spatial_views_info

# 左右に分離
results = split_spatial_video("IMG_0855.MOV")
print(results["left"], results["right"])

# Side-by-Side を作成
sbs_path = create_side_by_side("IMG_0855.MOV", half_width=True)
print(sbs_path)

# 情報を取得
info = get_spatial_views_info("IMG_0855.MOV")
for v in info.views:
    print(f"view_id={v.view_id} -> {v.eye}")
```

## 仕組み

MV-HEVC（Multi-View HEVC）には複数の「view」が含まれています。ffmpeg の HEVC デコーダーに `-view_ids` オプションを渡すことで、特定の view のみをデコード・出力できます。

このツールは ffprobe で各 view が左右どちらの目かを自動判別し、ffmpeg で抽出・再エンコード（またはコピー）します。
