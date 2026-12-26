@echo off
rem Builds the engines for P12 and for branches (N25). The work is done by build.py in this folder, whose first lines explain everything.
rem Every step needs a consent of the laptop's owner of its own.
rem
rem   cmd /c engines\patches\branches\build.cmd check               do all patches apply? Compiles nothing
rem   cmd /c engines\patches\branches\build.cmd gpu --approved      ggml-vulkan.dll for P12
rem   cmd /c engines\patches\branches\build.cmd trees --approved    ggml-vulkan.dll for P12 and branches
rem   cmd /c engines\patches\branches\build.cmd llama --approved    llama.dll for branches
rem   cmd /c engines\patches\branches\build.cmd server --approved   llama-server for branches
rem   cmd /c engines\patches\branches\build.cmd cpu --approved      only to trace errors: ggml-cpu.dll
rem   cmd /c engines\patches\branches\build.cmd stop                ends it
python -I -B "%~dp0build.py" %*
exit /b %errorlevel%
