from flask import Flask, render_template, request, Response
from pytubefix import YouTube, exceptions
import os
import urllib.parse
import logging

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("app.log")
    ]
)

app = Flask(__name__)

DOWNLOAD_FOLDER = "downloads"
if not os.path.exists(DOWNLOAD_FOLDER):
    os.makedirs(DOWNLOAD_FOLDER)

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        url = request.form.get("url")
        if not url or "youtube.com" not in url.lower() and "youtu.be" not in url.lower():
            logging.warning(f"Invalid URL provided: {url}")
            return render_template("index.html", error="Please provide a valid YouTube URL.")
        try:
            logging.info(f"Processing YouTube URL: {url}")
            yt = YouTube(url, use_oauth=False, allow_oauth_cache=False)
            logging.info(f"Video title: {yt.title}")
            # Filter for progressive streams only to ensure audio
            streams = yt.streams.filter(progressive=True, file_extension="mp4").order_by("resolution").desc()
            if not streams:
                logging.warning(f"No progressive streams found for video: {url}")
                return render_template("index.html", error="No progressive streams (with audio) found. Try another video or lower resolution.")
            encoded_url = urllib.parse.quote(url, safe="")
            logging.debug(f"Streams found: {[str(s) for s in streams]}")
            return render_template("download.html", yt=yt, streams=streams, encoded_url=encoded_url)
        except exceptions.AgeRestrictedError:
            logging.error(f"Age-restricted video: {url}")
            return render_template("index.html", error="This video is age-restricted and cannot be downloaded without authentication.")
        except exceptions.VideoUnavailable:
            logging.error(f"Video unavailable: {url}")
            return render_template("index.html", error="This video is unavailable or region-locked.")
        except exceptions.PytubeError as e:
            logging.error(f"Pytube error: {str(e)}")
            if "HTTP Error 400" in str(e):
                return render_template("index.html", error="Failed to fetch video data (HTTP 400). The video may be restricted or there’s an issue with the YouTube API.")
            return render_template("index.html", error=f"Pytube error: {str(e)}")
        except Exception as e:
            logging.error(f"Unexpected error: {str(e)}")
            return render_template("index.html", error=f"An unexpected error occurred: {str(e)}")
    return render_template("index.html")

@app.route("/download/<itag>/<path:encoded_url>")
def download(itag, encoded_url):
    try:
        url = urllib.parse.unquote(encoded_url)
        logging.info(f"Download requested for URL: {url}, itag: {itag}")
        yt = YouTube(url, use_oauth=False, allow_oauth_cache=False)
        stream = yt.streams.get_by_itag(itag)
        if not stream:
            logging.error(f"Stream with itag {itag} not found for URL: {url}")
            return "Stream not found!", 404
        if not stream.includes_audio_track:
            logging.warning(f"Stream {itag} does not include audio for URL: {url}")
            return "Selected stream does not include audio!", 400
        logging.info(f"Downloading stream: {stream.resolution} for video: {yt.title}")
        out_file = stream.download(output_path=DOWNLOAD_FOLDER)
        if not os.path.exists(out_file):
            logging.error(f"File not found after download: {out_file}")
            return "File not found after download!", 500
        def generate():
            with open(out_file, "rb") as f:
                yield from f
            logging.info(f"Cleaning up file: {out_file}")
            os.remove(out_file)
        return Response(
            generate(),
            mimetype=stream.mime_type,
            headers={"Content-Disposition": f"attachment; filename={os.path.basename(out_file)}"}
        )
    except exceptions.PytubeError as e:
        logging.error(f"Download error: {str(e)}")
        return f"Download error: {str(e)}", 500
    except Exception as e:
        logging.error(f"Unexpected download error: {str(e)}")
        return f"Unexpected download error: {str(e)}", 500

if __name__ == "__main__":
    app.run(debug=True)