from concurrent.futures import ThreadPoolExecutor


_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="facetrack-video")


def submit_video(video_id):
    from .video_processor import process_video_task

    return _executor.submit(process_video_task, video_id)
