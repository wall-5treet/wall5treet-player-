# Wall5Treet Player

A free, offline media player for Windows 10 and 11 (64-bit), with audio and video effects. Plays video and audio using FFmpeg decoders.

Developed by Kayiira Tonny, Wall5Treet Corporations.

**Download:** open the *Releases* page and run `Wall5Treet Player Setup.exe`.

## Publish this project (once)
1. Create a free account on github.com.
2. Create a new **public** repository, for example `wall5treet-player`.
3. Upload everything in this folder, including the `.github` folder.
4. Open **Actions**, choose **Release**, press **Run workflow**, type `1.2`.
5. After a few minutes the installer appears under **Releases**. Share that link.

## Release an update
1. Edit `app/wall5treet.py` (on GitHub: open the file and press the pencil), then commit.
2. **Actions > Release > Run workflow**, with a higher number such as `1.3`.
3. Installed copies check for a newer release when they start (with internet) and offer the download page.
   Running the new installer replaces the old version and keeps settings.

Try your change before releasing: run the workflow only when you are ready, then install and test it yourself first.

## Licence
GPL-3.0 (see `LICENSE`). Bundled components keep their own licences, listed in the installed `licenses` folder.
Encoder libraries are replaced by empty placeholders during the build, because a player does not use them.
