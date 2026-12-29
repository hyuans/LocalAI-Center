import Cocoa
let root=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/LocalAIStandard")
let endpoint=URL(string:"http://127.0.0.1:8765/")!
class Controller:NSObject,NSApplicationDelegate {
 let item=NSStatusBar.system.statusItem(withLength:NSStatusItem.variableLength)
 let proc=Process()
 var ready=false
 var closing=false
 func applicationDidFinishLaunching(_ notification:Notification){
  let menu=NSMenu()
  item.button?.image=NSImage(systemSymbolName:"square.3.layers.3d",accessibilityDescription:"本地 AI 控制中心")
  item.button?.toolTip="本地 AI 控制中心"
  for (name,action) in [("打开本地 AI 控制中心",#selector(show)),("打开推理 监控台",#selector(metrics)),("退出控制中心（保留推理服务）",#selector(quit))]{
   let m=menu.addItem(withTitle:name, action:action,keyEquivalent:"");m.target=self
  }
  item.menu=menu
  proc.executableURL=root.appendingPathComponent("runtime/bin/python3")
  proc.arguments=["-Es","work/center/server.py"]
  proc.currentDirectoryURL=root
  let log=root.appendingPathComponent("work/center/service.log")
  FileManager.default.createFile(atPath:log.path,contents:nil)
  let f=try? FileHandle(forWritingTo:log)
  proc.standardOutput=f;proc.standardError=f
  proc.terminationHandler={_ in DispatchQueue.main.async{if !self.closing{self.fail("控制服务已退出，请检查端口 8765 和工作目录权限。")}}}
  do {try proc.run();probe(60)} catch { fail(error.localizedDescription) }
 }
 func probe(_ left:Int){
  if left==0{fail("控制台未能启动，请检查端口 8765 和 service.log。");return}
  URLSession.shared.dataTask(with:endpoint){ data,_,_ in
   DispatchQueue.main.async{
    if let data=data,String(decoding:data,as:UTF8.self).contains("本地 AI 控制中心"),self.proc.isRunning{
     self.ready=true;self.show()
    }else if !self.closing{DispatchQueue.main.asyncAfter(deadline:.now()+0.25){self.probe(left-1)}}
   }
  }.resume()
 }
 func fail(_ msg:String){closing=true;let a=NSAlert();a.messageText="本地 AI 控制中心";a.informativeText=msg;a.runModal();quit()}
 func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows flag:Bool)->Bool{show();return true}
 @objc func show(){if ready{NSWorkspace.shared.open(endpoint)}}
 @objc func metrics(){NSWorkspace.shared.open(URL(string:"http://127.0.0.1:8098/")!)}
 @objc func quit(){closing=true;NSApp.terminate(nil)}
 func applicationWillTerminate(_ n:Notification){closing=true;if proc.isRunning{proc.terminate()}}
}
let application=NSApplication.shared
let controller=Controller()
application.delegate=controller
application.run()
