To install this config, copy .tmux.conf to $HOME and the 
contents of the scripts folder to $HOME/.config/tmux/

Mouse selection uses tmux 3.7 or newer and macOS pbcopy. Drag to copy
text, double-click a word or triple-click a line. These gestures belong to
tmux even in applications that request mouse input. Use Command-V to paste.
Scroll up for history and press Escape to return to the application.

Run `python3 tests/test_mouse.py` to replay mouse gestures on a private
tmux server with a temporary clipboard.

---------------------------------------------------------------------

Permission to use, copy, modify, and/or distribute this software
for any purpose with or without fee is hereby granted.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR
OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
OTHER DEALINGS IN THE SOFTWARE.