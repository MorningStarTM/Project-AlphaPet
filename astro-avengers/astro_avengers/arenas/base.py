"""
One arena loop, shared by every task and every controller.

The important property is that a human demonstration and a policy rollout go
through *this same function*. Same task, same success criterion, same 7-bit
action space -- so a trained policy's success rate is directly comparable to
the human's on the episodes it learned from. Two separate loops would drift
apart and quietly invalidate that comparison.
"""

import pygame

from astro_avengers.const import SCREEN_WIDTH, SCREEN_HEIGHT
from astro_avengers.Utils.action_encode import MultiBinaryActionCodec
from astro_avengers.Utils.data_recorder import DataRecorder
from astro_avengers.Utils.observation import ObservationBuilder
from astro_avengers.arenas.tasks import make_task
from astro_avengers.arenas.world import World

BUTTONS = ["LEFT", "RIGHT", "UP", "DOWN", "SHOOT", "SHIELD", "LASER"]


class EpisodeResult(object):
    def __init__(self, task, command, canonical, seed, success, reason,
                 frames, duration_sec, path=None):
        self.task = task
        self.command = command
        self.canonical = canonical
        self.seed = seed
        self.success = success
        self.reason = reason
        self.frames = frames
        self.duration_sec = duration_sec
        self.path = path

    @property
    def saved(self):
        return self.path is not None

    def __repr__(self):
        return ("<Episode %s success=%s reason=%s frames=%d>"
                % (self.task, self.success, self.reason, self.frames))


class HumanDriver(object):
    """Keyboard -> action vector. The labels in the dataset come from here."""

    def __init__(self, codec):
        self.codec = codec

    def act(self, world, obs, keys):
        return self.codec.sanitize(self.codec.encode_from_keys(keys, pygame))


class PolicyDriver(object):
    """
    Wraps any callable `fn(obs_dict, world) -> 7-length 0/1 vector`.

    Lets a trained policy be evaluated on the identical arenas without the
    arena knowing anything about the model.
    """

    def __init__(self, fn, codec):
        self.fn = fn
        self.codec = codec

    def act(self, world, obs, keys):
        return self.codec.sanitize(self.fn(obs, world))


class BaseArena(object):
    def __init__(self, fps=60, headless=False, record=True, save_frames=True,
                 save_every_n_frames=2, out_dir="data/trajectories",
                 obs_builder=None, caption="AlphaPet Arena"):
        pygame.init()
        self.fps = fps
        self.headless = headless
        self.clock = pygame.time.Clock()

        if headless:
            # pygame needs a video mode before `convert_alpha()` works, even
            # when nothing is shown, so open a hidden one and render to an
            # off-screen surface. Set SDL_VIDEODRIVER=dummy for true headless
            # runs (CI, batch policy evaluation).
            if pygame.display.get_surface() is None:
                try:
                    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT),
                                            getattr(pygame, "HIDDEN", 0))
                except pygame.error:
                    pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
            self.screen = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        else:
            self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
            pygame.display.set_caption(caption)

        self.font = pygame.font.SysFont(None, 26)
        self.big_font = pygame.font.SysFont(None, 38)

        self.codec = MultiBinaryActionCodec(BUTTONS)
        self.obs_builder = obs_builder or ObservationBuilder()
        self.record = record
        self.recorder = DataRecorder(
            out_dir=out_dir,
            save_every_n_frames=save_every_n_frames,
            save_frames=save_frames,
            obs_columns=self.obs_builder.columns,
        ) if record else None

    # ------------------------------------------------------------------ main
    def run_episode(self, task, seed=None, driver=None, command=None, prompt=True):
        """
        Run one episode to termination.

        prompt=True shows the sampled command and waits for ENTER, which is the
        right protocol for human collection: the arena states the command and
        the human performs it, so the language label always matches the
        behaviour. Policy rollouts pass prompt=False.
        """
        if isinstance(task, str):
            task = make_task(task)

        world = World(seed=seed)
        task.setup(world)

        if command is None:
            command = task.command(world.rng)
        driver = driver or HumanDriver(self.codec)

        if prompt and not self.headless:
            if not self._prompt(command, task):
                return EpisodeResult(task.name, command, task.canonical, world.seed,
                                     None, "aborted", 0, 0.0)

        if self.recorder is not None:
            self.recorder.start_episode(
                command_text=command,
                task=task.name,
                canonical=task.canonical,
                seed=world.seed,
                action_buttons=BUTTONS,
                obs_schema=self.obs_builder.schema,
                extra_meta={"task_params": task.params, "fps": self.fps},
            )

        done = success = None
        reason = ""
        aborted = False
        restart = False
        elapsed_ms = 0

        while True:
            dt_ms = self.clock.tick(self.fps)
            elapsed_ms += dt_ms

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    aborted, reason = True, "quit"
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        aborted, reason = True, "aborted"
                    elif event.key == pygame.K_RETURN:
                        done, reason = True, "ended_by_user"
                    elif event.key == pygame.K_r:
                        aborted, restart, reason = True, True, "restart"
            if aborted:
                break

            obs = self.obs_builder.build(world, goal_point=task.goal_point(world))
            keys = pygame.key.get_pressed()
            action = driver.act(world, obs, keys)
            self.codec.apply_to_pet(world.pet, action)

            world.update()
            task.update(world)

            # ---- draw (before recording, so saved frames are not black) ----
            self.screen.fill((0, 0, 0))
            world.draw(self.screen, self.font)
            if world.pet.laser_active:
                world.pet.draw_laser(self.screen, world.enemies())
            self._draw_hud(command, task, world)

            if self.recorder is not None:
                self.recorder.record(self.screen, world.pet, action, dt_ms,
                                     obs=obs, progress=task.progress(world))

            if not self.headless:
                pygame.display.flip()

            if done is None or done is False:
                done, success, reason_now = task.status(world)
                if done:
                    reason = reason_now
                elif task._timeout(world, self.fps):
                    done, reason = True, "timeout"
                    success = self._final_success(task, world)
            if done:
                if success is None:
                    success = self._final_success(task, world)
                break

        duration = elapsed_ms / 1000.0
        path = None
        if self.recorder is not None and not aborted:
            path = self.recorder.finish(success=success, reason=reason,
                                        duration_sec=duration)
        elif self.recorder is not None:
            self.recorder.discard()

        result = EpisodeResult(task.name, command, task.canonical, world.seed,
                               success, reason, world.frame, duration, path)
        result.restart = restart
        return result

    def run_session(self, task_name, episodes=1, seed=None, driver=None,
                    prompt=True, task_params=None):
        """Run N episodes of one task back to back, re-sampling the phrasing."""
        results = []
        task_params = task_params or {}
        episode = 0
        while episode < episodes:
            ep_seed = None if seed is None else seed + episode
            task = make_task(task_name, **task_params)
            result = self.run_episode(task, seed=ep_seed, driver=driver, prompt=prompt)
            if getattr(result, "restart", False):
                continue  # redo this episode, nothing was saved
            results.append(result)
            if result.reason == "quit":
                break
            episode += 1
        return results

    # ----------------------------------------------------------------- views
    def _final_success(self, task, world):
        if hasattr(task, "final_success"):
            return bool(task.final_success(world))
        done, success, _ = task.status(world)
        return bool(success) if success is not None else False

    def _prompt(self, command, task):
        """Show the command, wait for ENTER. Returns False if the user quit."""
        waiting = True
        while waiting:
            self.clock.tick(30)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return False
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        waiting = False
                    elif event.key == pygame.K_ESCAPE:
                        return False

            self.screen.fill((0, 0, 0))
            title = self.big_font.render("Command", True, (255, 255, 255))
            cmd = self.big_font.render('"%s"' % command, True, (255, 220, 90))
            sub = self.font.render("task: %s   |   ENTER to start" % task.name,
                                   True, (170, 170, 170))
            keys = self.font.render(
                "W/S move   A/D rotate   LCTRL shoot   C shield   X laser   "
                "ENTER finish   R restart   ESC discard", True, (130, 130, 130))
            self.screen.blit(title, (60, 240))
            self.screen.blit(cmd, (60, 290))
            self.screen.blit(sub, (60, 350))
            self.screen.blit(keys, (60, SCREEN_HEIGHT - 60))
            pygame.display.flip()
        return True

    def _draw_hud(self, command, task, world):
        lines = ['"%s"' % command] + task.hud(world)
        y = 10
        for i, line in enumerate(lines):
            color = (255, 220, 90) if i == 0 else (235, 235, 235)
            self.screen.blit(self.font.render(line, True, color), (10, y))
            y += 24

        # progress bar -- immediate feedback keeps demonstrations consistent
        progress = max(0.0, min(1.0, task.progress(world)))
        bar_w, bar_h = 220, 8
        x, y = 10, y + 4
        pygame.draw.rect(self.screen, (60, 60, 60), (x, y, bar_w, bar_h))
        pygame.draw.rect(self.screen, (120, 220, 120),
                         (x, y, int(bar_w * progress), bar_h))

        remaining = max(0, int(task.max_seconds - world.frame / float(self.fps)))
        clock = self.font.render("%ds" % remaining, True, (170, 170, 170))
        self.screen.blit(clock, (SCREEN_WIDTH - 60, 10))
