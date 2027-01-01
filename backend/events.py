import asyncio
import json
from threading import Lock


_subscribers = {}
_subscribers_lock = Lock()


async def subscribe(video_id):
    queue = asyncio.Queue()
    with _subscribers_lock:
        _subscribers.setdefault(video_id, set()).add((asyncio.get_running_loop(), queue))
    return queue


async def unsubscribe(video_id, queue):
    with _subscribers_lock:
        listeners = _subscribers.get(video_id, set())
        listeners_copy = {
            listener for listener in listeners if listener[1] is not queue
        }
        if listeners_copy:
            _subscribers[video_id] = listeners_copy
        else:
            _subscribers.pop(video_id, None)


def publish(video_id, event_type, payload):
    message = {"type": event_type, **payload}
    encoded = json.dumps(message)
    with _subscribers_lock:
        listeners = tuple(_subscribers.get(video_id, ()))
    for loop, queue in listeners:
        if not loop.is_closed():
            loop.call_soon_threadsafe(queue.put_nowait, encoded)
