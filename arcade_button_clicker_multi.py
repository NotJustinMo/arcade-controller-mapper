import sys
import time
from pathlib import Path

import pygame
import pyautogui


CONFIG_FILENAME = "button_config.txt"
LOG_FILENAME = "button_clicker_log.txt"

pyautogui.PAUSE = 0
pyautogui.FAILSAFE = True


def get_program_folder() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parent


PROGRAM_FOLDER = get_program_folder()
CONFIG_PATH = PROGRAM_FOLDER / CONFIG_FILENAME
LOG_PATH = PROGRAM_FOLDER / LOG_FILENAME


def write_log(message: str) -> None:
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}"

    print(line, flush=True)

    try:
        with LOG_PATH.open("a", encoding="utf-8") as log_file:
            log_file.write(line + "\n")
    except OSError:
        pass


def load_config() -> dict[int, list[tuple]]:
    """
    Supported formats:

    BUTTON <number> CLICK <x> <y>
    BUTTON <number> KEY <key>
    """

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Could not find:\n{CONFIG_PATH}\n\n"
            "Create button_config.txt beside the program."
        )

    mappings: dict[int, list[tuple]] = {}

    with CONFIG_PATH.open("r", encoding="utf-8") as config_file:
        for line_number, raw_line in enumerate(config_file, start=1):
            line = raw_line.strip()

            if not line or line.startswith("#"):
                continue

            parts = line.split()

            if len(parts) < 4:
                write_log(
                    f"Ignoring line {line_number}: invalid format: {line}"
                )
                continue

            if parts[0].upper() != "BUTTON":
                write_log(
                    f"Ignoring line {line_number}: line must begin with BUTTON."
                )
                continue

            try:
                button_number = int(parts[1])
            except ValueError:
                write_log(
                    f"Ignoring line {line_number}: invalid button number."
                )
                continue

            action = parts[2].upper()

            if action == "CLICK":
                if len(parts) != 5:
                    write_log(
                        f"Ignoring line {line_number}: expected "
                        "'BUTTON <number> CLICK <x> <y>'"
                    )
                    continue

                try:
                    x = int(parts[3])
                    y = int(parts[4])
                except ValueError:
                    write_log(
                        f"Ignoring line {line_number}: coordinates must be integers."
                    )
                    continue

                mappings.setdefault(button_number, []).append(("CLICK", x, y))

            elif action == "KEY":
                if len(parts) != 4:
                    write_log(
                        f"Ignoring line {line_number}: expected "
                        "'BUTTON <number> KEY <key>'"
                    )
                    continue

                key = parts[3].lower()

                if key not in pyautogui.KEYBOARD_KEYS:
                    write_log(
                        f"Ignoring line {line_number}: unsupported key '{key}'."
                    )
                    continue

                mappings.setdefault(button_number, []).append(("KEY", key))

            else:
                write_log(
                    f"Ignoring line {line_number}: unknown action '{action}'."
                )

    if not mappings:
        raise RuntimeError(
            "No valid mappings were found in button_config.txt."
        )

    return mappings


def initialize_joysticks() -> dict[int, pygame.joystick.Joystick]:
    pygame.init()
    pygame.joystick.init()

    joysticks: dict[int, pygame.joystick.Joystick] = {}

    for device_index in range(pygame.joystick.get_count()):
        joystick = pygame.joystick.Joystick(device_index)
        joystick.init()

        instance_id = joystick.get_instance_id()
        joysticks[instance_id] = joystick

        write_log(
            f"Controller detected: {joystick.get_name()} | "
            f"Buttons: {joystick.get_numbuttons()}"
        )

    return joysticks


def release_all_keys(mappings: dict[int, list[tuple]]) -> None:
    for actions in mappings.values():
        for action in actions:
            if action[0] == "KEY":
                try:
                    pyautogui.keyUp(action[1])
                except Exception:
                    pass


def main() -> None:
    write_log("Starting Arcade Controller Mapper.")

    mappings = load_config()

    for button_number, actions in sorted(mappings.items()):
        for action in actions:
            if action[0] == "CLICK":
                _, x, y = action
                write_log(f"Button {button_number} -> click X={x}, Y={y}")

            elif action[0] == "KEY":
                _, key = action
                write_log(f"Button {button_number} -> keyboard key '{key}'")

    joysticks = initialize_joysticks()

    if not joysticks:
        raise RuntimeError(
            "No joystick was detected.\n\n"
            "Connect the Generic USB Joystick and restart the program."
        )

    write_log("Listening for joystick input.")

    # Preserve the original event.wait() architecture for controller responsiveness.
    #
    # Automated mouse clicks are made as real press/release sequences:
    # mouse DOWN -> hold for CLICK_HOLD_TIME -> mouse UP.
    #
    # If a button has multiple CLICK actions:
    # first click begins immediately,
    # then the next click begins MULTI_CLICK_DELAY after the previous click is released.
    CLICK_HOLD_TIME = 0.075
    MULTI_CLICK_DELAY = 0.40

    MOUSE_RELEASE_EVENT = pygame.event.custom_type()
    MULTI_CLICK_EVENT = pygame.event.custom_type()

    # button_number -> {
    #     "actions": [...],
    #     "next_index": int
    # }
    active_click_sequences: dict[int, dict] = {}

    # Tracks which automated click currently has the mouse held down.
    # Only one real mouse pointer exists, so automated clicks are serialized.
    mouse_press_state = {
        "active": False,
        "button_number": None,
        "x": None,
        "y": None,
    }

    def schedule_mouse_release() -> None:
        pygame.time.set_timer(
            MOUSE_RELEASE_EVENT,
            max(1, int(CLICK_HOLD_TIME * 1000)),
            loops=1,
        )

    def schedule_next_click() -> None:
        pygame.time.set_timer(
            MULTI_CLICK_EVENT,
            max(1, int(MULTI_CLICK_DELAY * 1000)),
            loops=1,
        )

    def begin_mouse_click(button_number: int, x: int, y: int) -> bool:
        """
        Start a non-blocking mouse click.
        Returns False if another automated click currently holds the mouse down.
        """
        if mouse_press_state["active"]:
            return False

        pyautogui.moveTo(x, y)
        pyautogui.mouseDown()

        mouse_press_state["active"] = True
        mouse_press_state["button_number"] = button_number
        mouse_press_state["x"] = x
        mouse_press_state["y"] = y

        write_log(f"Mouse down X={x}, Y={y}")
        schedule_mouse_release()
        return True

    try:
        while True:
            # Same event model as the original working script:
            # process one event, then wait for the next.
            event = pygame.event.wait()

            if event.type == pygame.QUIT:
                break

            elif event.type == pygame.JOYDEVICEADDED:
                joystick = pygame.joystick.Joystick(event.device_index)
                joystick.init()

                joysticks[joystick.get_instance_id()] = joystick

                write_log(
                    f"Controller connected: {joystick.get_name()} | "
                    f"Buttons: {joystick.get_numbuttons()}"
                )

            elif event.type == pygame.JOYDEVICEREMOVED:
                joystick = joysticks.pop(event.instance_id, None)

                if joystick:
                    write_log(
                        f"Controller disconnected: {joystick.get_name()}"
                    )

                release_all_keys(mappings)

            elif event.type == pygame.JOYBUTTONDOWN:
                button_number = event.button
                write_log(f"Button pressed: {button_number}")

                actions = mappings.get(button_number)

                if actions is None:
                    write_log(
                        f"No action configured for button {button_number}."
                    )
                    continue

                click_actions = [
                    action for action in actions if action[0] == "CLICK"
                ]
                key_actions = [
                    action for action in actions if action[0] == "KEY"
                ]

                # Keyboard mappings retain original behavior exactly.
                for action in key_actions:
                    _, key = action
                    pyautogui.keyDown(key)
                    write_log(f"Key down: {key}")

                if len(click_actions) == 1:
                    # Single automated click: real mouse press/release.
                    if button_number not in active_click_sequences:
                        active_click_sequences[button_number] = {
                            "actions": click_actions,
                            "next_index": 0,
                        }

                    _, x, y = click_actions[0]

                    if begin_mouse_click(button_number, x, y):
                        active_click_sequences[button_number]["next_index"] = 1

                elif len(click_actions) > 1:
                    # Ignore repeated presses while this button's sequence is running.
                    if button_number in active_click_sequences:
                        write_log(
                            f"Button {button_number} multi-click sequence "
                            "already running; extra press ignored."
                        )
                    else:
                        active_click_sequences[button_number] = {
                            "actions": click_actions,
                            "next_index": 0,
                        }

                        _, x, y = click_actions[0]

                        if begin_mouse_click(button_number, x, y):
                            active_click_sequences[button_number]["next_index"] = 1
                        else:
                            # Could not start because another automated click
                            # currently owns the mouse. Cancel this sequence.
                            del active_click_sequences[button_number]
                            write_log(
                                f"Button {button_number} click sequence could not "
                                "start because another automated click is active."
                            )

            elif event.type == pygame.JOYBUTTONUP:
                button_number = event.button
                actions = mappings.get(button_number, [])

                # Keyboard mappings retain original behavior exactly.
                for action in actions:
                    if action[0] == "KEY":
                        _, key = action
                        pyautogui.keyUp(key)
                        write_log(f"Key up: {key}")

            elif event.type == MOUSE_RELEASE_EVENT:
                if mouse_press_state["active"]:
                    button_number = mouse_press_state["button_number"]
                    x = mouse_press_state["x"]
                    y = mouse_press_state["y"]

                    pyautogui.mouseUp()
                    write_log(f"Mouse up X={x}, Y={y}")

                    mouse_press_state["active"] = False
                    mouse_press_state["button_number"] = None
                    mouse_press_state["x"] = None
                    mouse_press_state["y"] = None

                    sequence = active_click_sequences.get(button_number)

                    if sequence is not None:
                        actions = sequence["actions"]
                        next_index = sequence["next_index"]

                        if next_index >= len(actions):
                            del active_click_sequences[button_number]
                            write_log(
                                f"Button {button_number} click sequence finished."
                            )
                        else:
                            # Wait before beginning the next click.
                            schedule_next_click()

            elif event.type == MULTI_CLICK_EVENT:
                if mouse_press_state["active"]:
                    # Extremely unlikely, but retry shortly if the mouse
                    # is still held by another automated click.
                    pygame.time.set_timer(
                        MULTI_CLICK_EVENT,
                        10,
                        loops=1,
                    )
                    continue

                # Find a sequence that still has another click waiting.
                for button_number in list(active_click_sequences):
                    sequence = active_click_sequences[button_number]
                    actions = sequence["actions"]
                    next_index = sequence["next_index"]

                    if next_index >= len(actions):
                        continue

                    _, x, y = actions[next_index]

                    if begin_mouse_click(button_number, x, y):
                        sequence["next_index"] = next_index + 1
                        break

    finally:
        pygame.time.set_timer(MOUSE_RELEASE_EVENT, 0)
        pygame.time.set_timer(MULTI_CLICK_EVENT, 0)

        if mouse_press_state["active"]:
            try:
                pyautogui.mouseUp()
            except Exception:
                pass

        release_all_keys(mappings)
        pygame.quit()


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        write_log("Program stopped.")

    except pyautogui.FailSafeException:
        write_log(
            "Emergency stop triggered because the mouse entered "
            "the top-left corner."
        )

    except Exception as error:
        write_log(f"ERROR: {error}")

        try:
            input("\nPress Enter to close...")
        except EOFError:
            pass

    finally:
        pygame.quit()