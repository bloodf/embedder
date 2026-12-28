# Orca Cloud description

The text of the Embedder listing on Orca Cloud. The listing is English only: paste the block below as it is. It fits the
4000-character limit. It links to [README.md](../README.md) for the full description. The images are the
four store feature images on `main`, so they show once the commit that adds them is merged. The "More plugins by
bloodf" line is the same in the plugin repositories; keep it in step with the README's table.

```markdown
Add pockets for magnets, NFC stickers and nuts to a copy of your OrcaSlicer project. Preview each cut in 3D before you apply it.

[Read the full guide](https://github.com/bloodf/embedder/blob/main/README.md)

![Place pockets where they belong](https://raw.githubusercontent.com/bloodf/embedder/main/assets/orca-cloud/embedder-feature-01-placement-en.png){align=center}

## Choose a pocket

- **Open** leaves a recess for an insert you fit after printing. It needs no pause.
- **Embedded** puts a cover over the insert. Embedder adds an OrcaSlicer pause before the cavity closes. Your printer profile needs working pause G-code. Check the sliced layers and the pause before printing.
- Choose a built-in size or save your own. For magnets, mark **N up** or **S up** and keep the list handy. The printer pause does not show polarity.

![Fit magnets into your prints](https://raw.githubusercontent.com/bloodf/embedder/main/assets/orca-cloud/embedder-feature-02-magnets-en.png){align=center}

## Start a project

1. Subscribe on this page. In OrcaSlicer 2.5.0 or newer open **Plugins**, click **Refresh**, activate Embedder and allow the background thread.
2. Open the **Embedder** tab and choose **Load project**. Pick an insert, select a face and press **Add pocket**. Without WebGL, use **Place without the 3D view**. Check the preview and dimensions.
3. For evenly spaced magnets on the base, try **Fridge magnets on the bottom**. Choose one object or **All objects** and review the proposed locations.
4. Press **Apply** to write a new project. Then press **Open in OrcaSlicer**. If you decline the launch or it fails, open the path shown on the result card with **File > Open Project**. Use **File > Save Project As** to keep your own copy outside plugin storage.

![Make room for NFC stickers](https://raw.githubusercontent.com/bloodf/embedder/main/assets/orca-cloud/embedder-feature-03-nfc-en.png){align=center}

## Before you print

Slice the new copy. If you change layer heights, recheck the pause positions. At a pause, make sure each insert is seated below the next layer before you resume. Magnets can lift toward a steel nozzle.

![Pause at the right layer](https://raw.githubusercontent.com/bloodf/embedder/main/assets/orca-cloud/embedder-feature-04-pause-en.png){align=center}

## Privacy

Embedder works locally on an exported project copy. It saves results in its own folder, leaves your original unchanged and sends nothing to a printer or network.

Available in English, Brazilian Portuguese, Spanish, German, Simplified Chinese, Polish and Russian.

## More plugins by bloodf

[Organizer](https://cloud.orcaslicer.com/p/5bf381fd42d4) · [Print Calculator](https://cloud.orcaslicer.com/p/521c07cf6de2) · [Spooler](https://cloud.orcaslicer.com/p/50c35dcbd6f3) · [Kobra Control](https://cloud.orcaslicer.com/p/59c786285255) · [U1 Control](https://cloud.orcaslicer.com/p/55b8c347d443)

Source only · [Flashforge Control](https://github.com/bloodf/flashforgecontrol) · [Creality Control](https://github.com/bloodf/crealitycontrol)
```
