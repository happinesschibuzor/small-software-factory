
from small_software_factory.sandbox.docker_manager import DockerSandbox


def test_docker_timeout():
    sandbox = DockerSandbox(timeout=5)

    try:
        sandbox.create_workspace(".")
        sandbox.start_container()

        result = sandbox.execute([
            "python",
            "-c",
            "import time; time.sleep(15)",
        ])

        print(result)

    except TimeoutError as error:
        print(f"Timeout test passed: {error}")

    finally:
        sandbox.cleanup()


if __name__ == "__main__":
    test_docker_timeout()
