from robotics_core import Stamp
from robotics_core.transport import Channel


def main() -> None:
    queue = Channel(
        frame="camera",
        clock="simulation",
        policy="latest",
        capacity=1,
        max_age_ns=50_000_000,
        max_payload_bytes=4096,
    )
    assert queue.send(0, Stamp("camera", "simulation", 0, 100), b"observation")
    message = queue.receive(200, "simulation")
    assert message and message.payload == b"observation"
    queue.close()
    print(message.payload)


if __name__ == "__main__":
    main()
