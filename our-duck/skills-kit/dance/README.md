# Duck Dance

## Toca Toca video take

Open [the Toca Toca dashboard](toca-toca/Open%20Toca%20Toca%20Dance.command) on the Mac. Watch the digital-twin preview through the end to unlock **Run on the duck**. Set the duck upright on a clear, level floor for the live run. **Stop** ends the take and returns the duck to Stand.

The 24-count routine uses the original track’s 126 BPM. Film the duck after the four-beat count-in and align the song in your editor. The preview includes a metronome. [Official track](https://www.youtube.com/watch?v=L5GwTfI_PD8)

**Use the built-in music demo** from Remote Control. With the physical controller disconnected and the duck steady, click **Start walking** (开始走), **Enable listening** (开启监听), and **Listen to music** (听音乐). Play a song near the duck and click **Dance to Music** (随乐律动). Use **Stop dancing** (停止律动) when finished. Studio follows the beat with small head movements. How much the body follows depends on the active motion model.

**Save the choreographed routine** by opening `Install Duck Dance.html` on the Mac. The bookmark saves the included combo through the current Studio login as **Duck Dance** under **Combo Actions** (组合动作). It also enables **J** for that Studio tab. Hold the button or **J** for 9.9 seconds. Studio runs the head and beak commands in sequence and returns both to neutral when you release or the routine ends. Reclick the bookmark after reloading Studio to re-enable the shortcut.

The designer’s 2026.12.3 page displays saved combos and labels its editor as a future feature. The bookmark uses the save operation already shipped in that release. The editable recipe is the JSON block in the installer. Playback uses Studio’s existing hold-to-run controls and the installed walk model for the head gestures.

## Keyboard

In stock Studio, Tab to the saved **Duck Dance** button, hold **Enter**, and release to stop.

Replace an earlier **Save Duck Dance** bookmark once to get the **J** shortcut from the current installer.

The optional `duck-dance-j.patch` makes **J** a built-in shortcut and shows the key on the button. Apply it from the root of a local `microduck-replica` checkout at designer revision `9b4accc`, with `PATCH_PATH` set to its full file path.

```sh
git apply --check --directory=software/studio "$PATCH_PATH"
git apply --directory=software/studio "$PATCH_PATH"
```

The shortcut takes effect when Studio serves the patched `web/pad.js` and the page is reloaded. With Remote Control active and the Duck Dance button enabled, hold **J** to dance and release to stop. **Esc**, loss of focus, and leaving Remote Control stop it too. **Space** keeps its existing torque-off behavior. An attached physical controller still follows Studio’s normal combo restrictions.
