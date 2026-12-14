using System;
using System.IO;
using System.IO.Compression;
using System.Text.RegularExpressions;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Windows.Forms;
using System.Drawing;
using Microsoft.Win32;
using P=System.IO.Path;

class Setup {
 const string Title="以撒手势控制器", Key=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\IsaacGestureLocal";
 static string root=P.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"IsaacGestureLocal");
 static string desktop=P.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),Title+".lnk");
 static string startup=P.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup),"Isaac Gesture Bridge.lnk");
 static string App(string f){return P.Combine(root,f);}
 static string Bridge(string game){return P.Combine(game,"mods","isaac_gesture_bridge");}
 static bool test=false;
 static Action<string> status=s=>{};
 static bool Game(string g){return File.Exists(P.Combine(g,"isaac-ng.exe")) && File.Exists(P.Combine(g,"savedatapath.txt"));}
 static string Detect(){
  var dirs=new List<string>{P.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),"Steam")};
  try{dirs.Add((string)Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam","SteamPath",""));}catch{}
  foreach(var p in Process.GetProcessesByName("steam"))try{dirs.Add(P.GetDirectoryName(p.MainModule.FileName));}catch{}
  foreach(var d in DriveInfo.GetDrives())if(d.DriveType==DriveType.Fixed)
   foreach(var n in new[]{"SteamLibrary","Steam",@"APPLICATION\steam"})dirs.Add(P.Combine(d.Name,n));
  foreach(var d in dirs.ToArray())try{
   foreach(string line in File.ReadLines(P.Combine(d,"steamapps","libraryfolders.vdf"))){
    var fields=line.Split('"');
    if(fields.Length>3&&fields[1]=="path")dirs.Add(fields[3].Replace(@"\\",@"\"));
   }
  }catch{}
  return dirs.Where(d=>!string.IsNullOrEmpty(d)).Select(d=>P.GetFullPath(P.Combine(d,@"steamapps\common\The Binding of Isaac Rebirth"))).FirstOrDefault(Game)??"";
 }
 static void Idle(){
  if(!test && (Process.GetProcessesByName("isaac-ng").Length>0||Process.GetProcessesByName("isaac").Length>0))throw new Exception("请先退出以撒，再重试。");
 }
 static void Link(string file,string target,string args){
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  dynamic l=shell.CreateShortcut(file);
  l.TargetPath=target;l.Arguments=args;l.WorkingDirectory=root;l.Description=Title;l.Save();
 }
 static void Stop(){
  if(test)return;
  try{using(var e=EventWaitHandle.OpenExisting(@"Local\IsaacGestureQuitWatcher")){e.Set();Thread.Sleep(1200);}}catch(WaitHandleCannotBeOpenedException){}
 }
 static void Install(string game,bool auto,bool shortcut){
  Idle();
  if(!Game(game))throw new Exception("请选择含 isaac-ng.exe 和 savedatapath.txt 的游戏目录。");
  if(Directory.Exists(root))throw new Exception("检测到已有安装。请先在 Windows 已安装的应用中卸载旧版，配置会保留。");
  string mod=Bridge(game),stage=P.Combine(P.GetDirectoryName(root),"ig"+Guid.NewGuid().ToString("N").Substring(0,10));
  bool own=!Directory.Exists(mod), moved=false, created=false,linked=false,desk=false,reg=false;
  if(shortcut&&File.Exists(desktop))throw new Exception("桌面已有同名快捷方式，请取消创建选项或先重命名。");
  if(auto&&File.Exists(startup)&&MessageBox.Show("已检测到旧版联动助手。是否备份并切换到新版？卸载时将恢复旧快捷方式。",Title,MessageBoxButtons.YesNo)!=DialogResult.Yes)throw new Exception("已取消。");
  Directory.CreateDirectory(stage);
  try{
   status("正在解压本地识别环境…");
   using(var z=new ZipArchive(typeof(Setup).Assembly.GetManifestResourceStream("payload"))){
    int i=0;
    foreach(var e in z.Entries){
     string f=P.GetFullPath(P.Combine(stage,Regex.Replace(e.FullName,"^IsaacGesturePortable/","")));
     if(!f.StartsWith(stage+P.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new Exception("安装包路径错误");
     Directory.CreateDirectory(P.GetDirectoryName(f));
     if(e.Name!=""){using(var input=e.Open())using(var output=new FileStream(f,FileMode.CreateNew,FileAccess.Write,FileShare.None)){if(e.Length>0)input.CopyTo(output);output.Flush();if(output.Length!=e.Length)throw new IOException(e.FullName+" expected "+e.Length+" got "+output.Length);}}
     if(++i%100==0)status("解压文件  "+i+" / "+z.Entries.Count);
    }
   }
   Directory.Move(stage,root);moved=true;string payload=root;if(!own && (!File.Exists(P.Combine(mod,"main.lua"))||!File.ReadAllBytes(P.Combine(mod,"main.lua")).SequenceEqual(File.ReadAllBytes(P.Combine(payload,"main.lua")))))throw new Exception("同名 Mod 内容不同。请先备份并移走该目录，再安装。未覆盖原文件。\n"+mod);
   status("正在检查识别模型和运行环境…");
   var pi=new ProcessStartInfo(P.Combine(payload,@"runtime\python.exe"),"-B run.py --check"){WorkingDirectory=payload,UseShellExecute=false,CreateNoWindow=true,RedirectStandardError=true};
   using(var proc=Process.Start(pi)){var err=proc.StandardError.ReadToEnd();proc.WaitForExit();if(proc.ExitCode!=0)throw new Exception("模型自检失败，已取消安装。"+err);}
   if(File.Exists(root+".config.json"))File.Copy(root+".config.json",P.Combine(payload,"config.json"),true);
   
   status("正在设置游戏联动…");
   if(own){
    Directory.CreateDirectory(mod);created=true;
    foreach(var n in new[]{"main.lua","metadata.xml"})File.Copy(App(n),P.Combine(mod,n));
   }
   if(shortcut){Link(desktop,App("start_game.bat"),"");desk=true;}
   string ps=P.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe");
   string args="-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File \""+App("follow_game.ps1")+"\" -Resident";
   if(auto){
    if(File.Exists(startup))File.Copy(startup,App("previous.lnk"));
    Stop();linked=true;Link(startup,ps,args);
   }
   File.WriteAllLines(App("install.info"),new[]{game,own.ToString(),auto.ToString(),shortcut.ToString()});
   if(!test){
    using(var k=Registry.CurrentUser.CreateSubKey(Key)){
     reg=true;k.SetValue("DisplayName",Title);k.SetValue("DisplayVersion","1.0.0");k.SetValue("InstallLocation",root);k.SetValue("UninstallString","\""+App("Uninstall.exe")+"\"");
    }
    if(auto)Process.Start(new ProcessStartInfo(ps,args){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true});
   }
  }catch{
   if(reg)Registry.CurrentUser.DeleteSubKeyTree(Key,false);
   if(linked){File.Delete(startup);if(File.Exists(App("previous.lnk")))File.Copy(App("previous.lnk"),startup);}
   if(desk)File.Delete(desktop);
   if(created){foreach(var n in new[]{"main.lua","metadata.xml"})File.Delete(P.Combine(mod,n));if(!Directory.EnumerateFileSystemEntries(mod).Any())Directory.Delete(mod);}
   if(moved)Directory.Delete(root,true);
   throw;
  }finally{try{Directory.Delete(stage,true);}catch{}}
 }
 static bool Ours(string path){
  if(!File.Exists(path))return false;
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  dynamic link=shell.CreateShortcut(path);
  return string.Equals((string)link.WorkingDirectory,root,StringComparison.OrdinalIgnoreCase);
 }
 static void Remove(){
  Idle();
  var data=File.ReadAllLines(App("install.info"));
  if(Ours(startup)){Stop();File.Delete(startup);}
  if(File.Exists(App("previous.lnk"))&&!File.Exists(startup))File.Copy(App("previous.lnk"),startup);
  if(Ours(desktop))File.Delete(desktop);
  string mod=Bridge(data[0]);
  if(data[1]=="True"&&Directory.Exists(mod)){
   foreach(var n in new[]{"main.lua","metadata.xml"}){
    string f=P.Combine(mod,n);
    if(File.Exists(f)&&File.ReadAllBytes(f).SequenceEqual(File.ReadAllBytes(App(n))))File.Delete(f);
   }
   if(!Directory.EnumerateFileSystemEntries(mod).Any())Directory.Delete(mod);
  }
  if(File.Exists(App("config.json")))File.Copy(App("config.json"),root+".config.json",true);
  Directory.Delete(root,true);
  if(!test)Registry.CurrentUser.DeleteSubKeyTree(Key,false);
 }
 [STAThread] static int Main(string[] a){
  Application.EnableVisualStyles();
  try{
#if REMOVE
   if(a.Length!=1 || a[0]!="remove"){
    Idle();
    if(MessageBox.Show("退出游戏和控制器后卸载。将移除本程序安装的未修改 Mod、程序和日志，保留灵敏度配置。",Title,MessageBoxButtons.OKCancel)!=DialogResult.OK)return 0;
    string tmp=P.Combine(P.GetTempPath(),"IsaacRemove-"+Guid.NewGuid().ToString("N")+".exe");
    File.Copy(Application.ExecutablePath,tmp);
    Process.Start(new ProcessStartInfo(tmp,"remove"){WorkingDirectory=P.GetTempPath()});
   }else{
    Thread.Sleep(900);Remove();MessageBox.Show("卸载完成，已保留配置。",Title);
   }
#else
   if(a.Length==1&&a[0]=="--self-test"){
    test=true;
    string dir=P.Combine(P.GetDirectoryName(Application.ExecutablePath),"t"+Guid.NewGuid().ToString("N").Substring(0,8));
    Directory.CreateDirectory(dir);
    string game=P.Combine(dir,"模拟 游戏");
    root=P.Combine(dir,"测试 安装");desktop=P.Combine(dir,"test.lnk");startup=P.Combine(dir,"auto.lnk");
    Directory.CreateDirectory(game);
    foreach(string n in new[]{"isaac-ng.exe","savedatapath.txt"})File.WriteAllText(P.Combine(game,n),"");
    Install(game,true,true);
    if(!File.Exists(P.Combine(Bridge(game),"main.lua"))||!Ours(desktop)||!Ours(startup))throw new Exception("installation");
    byte[] lua=File.ReadAllBytes(App("main.lua"));string config=File.ReadAllText(App("config.json"))+"  ";
    File.WriteAllText(App("config.json"),config);
    Remove();
    if(Directory.Exists(Bridge(game))||Directory.Exists(root)||File.Exists(desktop)||File.Exists(startup)||!File.Exists(root+".config.json"))throw new Exception("remove");
    Directory.CreateDirectory(Bridge(game));
    File.WriteAllBytes(P.Combine(Bridge(game),"main.lua"),lua);
    Install(game,false,false);
    if(File.ReadAllText(App("config.json"))!=config)throw new Exception("config");
    Remove();
    if(!File.ReadAllBytes(P.Combine(Bridge(game),"main.lua")).SequenceEqual(lua))throw new Exception("mod");
    File.WriteAllText(P.Combine(P.GetDirectoryName(dir),"result.txt"),"PASS: existing mod, config, setup, inference, shortcuts, uninstall. Detected: "+Detect());
    Directory.Delete(dir,true);return 0;
   }
   Form f=new Form{Text=Title+"  ·  安装",ClientSize=new Size(570,360),Font=new Font("Microsoft YaHei UI",10),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,AutoScaleMode=AutoScaleMode.Dpi};
   Label header=new Label{Text="安装以撒手势控制器",Location=new Point(24,18),Size=new Size(515,40),Font=new Font("Microsoft YaHei UI",16,FontStyle.Bold)};
   Label label=new Label{Text="选择游戏目录  ·  将同时安装本地 Lua Mod",Location=new Point(26,70),Size=new Size(510,26)};
   TextBox path=new TextBox{Text=Detect(),Location=new Point(28,99),Width=412};
   Button browse=new Button{Text="浏览…",Location=new Point(450,96),Size=new Size(92,32)};
   browse.Click+=delegate{using(var d=new FolderBrowserDialog{SelectedPath=path.Text})if(d.ShowDialog()==DialogResult.OK)path.Text=d.SelectedPath;};
   CheckBox auto=new CheckBox{Text="登录 Windows 后等待游戏，Mod 加载时自动启用摄像头",Location=new Point(28,142),Size=new Size(510,30),Checked=true};
   CheckBox desk=new CheckBox{Text="创建桌面快捷方式",Location=new Point(28,176),Size=new Size(510,30),Checked=true};
   Label desc=new Label{Text="画面在本地识别，诊断日志保存在本机。仅在游戏前台模拟按键。\n退出游戏后停止摄像头。安装到 %LocalAppData%\\IsaacGestureLocal",Location=new Point(26,217),Size=new Size(525,60)};
   Label msg=new Label{Text="请先退出游戏和旧版控制器。",Location=new Point(26,300),Size=new Size(373,50)};
   Button go=new Button{Text="安装",Location=new Point(412,290),Size=new Size(130,46),BackColor=Color.FromArgb(26,97,162),ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
   f.Controls.AddRange(new Control[]{header,label,path,browse,auto,desk,desc,msg,go});
   bool busy=false;
   f.FormClosing+=(s,e)=>{e.Cancel=busy;};
   status=s=>{msg.Text=s;Application.DoEvents();};
   go.Click+=delegate{
    busy=true;go.Enabled=browse.Enabled=path.Enabled=auto.Enabled=desk.Enabled=false;
    try{
     Install(P.GetFullPath(path.Text.Trim().Trim('"')),auto.Checked,desk.Checked);
     if(File.Exists(App("install.info"))){
      MessageBox.Show("安装完成。请在游戏 Mods 菜单确认 Isaac Gesture Bridge 已启用。\n"+(auto.Checked?"以后从 Steam 正常启动即可。":"请使用桌面快捷方式或 start_game.bat 启动。")+"\nCtrl+Alt+P 暂停，Ctrl+Alt+H 隐藏预览。",Title);
      busy=false;f.Close();
     }
    }catch(Exception ex){msg.Text="未完成安装";MessageBox.Show(ex.Message,Title);}
    finally{busy=false;go.Enabled=browse.Enabled=path.Enabled=auto.Enabled=desk.Enabled=true;}
   };
   Application.Run(f);
#endif
   return 0;
  }catch(Exception e){
   if(test)File.WriteAllText(P.Combine(P.GetDirectoryName(Application.ExecutablePath),"result.txt"),e.ToString());
   else MessageBox.Show(e.Message,Title);
   return 1;
  }
 }
}





