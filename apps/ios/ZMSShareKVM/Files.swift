import Foundation

/// 檔案：電腦傳來的（寫進「檔案」App → 我的 iPhone → 共用鍵鼠螢幕 → 收到的檔案），以及從其他 App 分享過來、要傳到電腦的。
final class Files {
    static let shared = Files()
    struct Err: LocalizedError { let m: String; var errorDescription: String? { m } }
    struct Item: Codable { var id: String; var name: String; var paths: [String]; var size: Int64; var peer: String; var at: Double }

    private let fm = FileManager.default
    private let lock = NSRecursiveLock()
    private let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    private let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
    private var inbox: URL { docs.appendingPathComponent("收到的檔案", isDirectory: true) }
    private var work: URL { caches.appendingPathComponent("recv", isDirectory: true) }
    private var share: URL { caches.appendingPathComponent("open", isDirectory: true) }
    private var index: URL { fm.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("received.json") }

    private struct Job { var files: [(rel: String, size: Int64)]; var got: [Int64]; var peer: String; var total: Int64 }
    private var jobs: [String: Job] = [:]
    private var open: [(id: String, name: String, url: URL, size: Int64)] = []
    private var items: [Item] = []

    private init() {
        try? fm.removeItem(at: work); try? fm.removeItem(at: share)          // 上次沒收完、沒傳完的暫存
        try? fm.createDirectory(at: index.deletingLastPathComponent(), withIntermediateDirectories: true)
        if let d = try? Data(contentsOf: index), let x = try? JSONDecoder().decode([Item].self, from: d) { items = x }
    }

    /// 對方給的檔名不能跑出資料夾
    private func clean(_ rel: String) -> String {
        let bad = CharacterSet(charactersIn: ":\\").union(.controlCharacters)
        let p = rel.split(separator: "/").map { $0.components(separatedBy: bad).joined(separator: "_").trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty && $0 != "." && $0 != ".." }
            .map { $0.hasPrefix(".") ? "_" + $0 : $0 }
        return p.isEmpty ? "檔案" : p.joined(separator: "/")
    }

    func command(_ cmd: String, _ args: [Any]) throws -> Any {
        lock.lock(); defer { lock.unlock() }
        let id = args.first as? String ?? ""
        switch cmd {
        case "recv_begin":
            let list = args.first as? [[String: Any]] ?? []
            var seen = Set<String>()
            let files = list.map { f -> (rel: String, size: Int64) in
                var r = clean(f["rel"] as? String ?? ""), n = 2
                let base = r
                while !seen.insert(r.lowercased()).inserted { r = numbered(base, n); n += 1 }
                return (r, max(0, (f["size"] as? NSNumber)?.int64Value ?? 0))
            }
            guard !files.isEmpty else { throw Err(m: "沒有檔案") }
            let total = files.reduce(Int64(0)) { $0 + $1.size }
            let free = (try? docs.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]).volumeAvailableCapacityForImportantUsage) ?? Int64.max
            guard total + 200_000_000 < free else { throw Err(m: "手機的儲存空間不足") }
            let job = UUID().uuidString
            for f in files {
                let u = work.appendingPathComponent(job).appendingPathComponent(f.rel)
                try fm.createDirectory(at: u.deletingLastPathComponent(), withIntermediateDirectories: true)
                guard fm.createFile(atPath: u.path, contents: nil) else { throw Err(m: "無法建立檔案 " + f.rel) }
            }
            jobs[job] = Job(files: files, got: files.map { _ in 0 }, peer: args.count > 1 ? "\(args[1])" : "", total: total)
            return ["id": job]
        case "recv_end":
            let dir = work.appendingPathComponent(id)
            guard let j = jobs.removeValue(forKey: id) else { throw Err(m: "這次傳送已取消") }
            defer { try? fm.removeItem(at: dir) }
            if args.count > 1, args[1] as? Bool == true { return ["cancel": true] }
            for (i, f) in j.files.enumerated() where j.got[i] != f.size { throw Err(m: "檔案不完整：" + f.rel) }
            try fm.createDirectory(at: inbox, withIntermediateDirectories: true)
            var paths: [String] = []
            for top in try fm.contentsOfDirectory(atPath: dir.path).sorted() {
                var name = top, n = 2
                while fm.fileExists(atPath: inbox.appendingPathComponent(name).path) { name = numbered(top, n); n += 1 }
                try fm.moveItem(at: dir.appendingPathComponent(top), to: inbox.appendingPathComponent(name))
                paths.append("收到的檔案/" + name)
            }
            let first = (paths[0] as NSString).lastPathComponent
            let it = Item(id: id, name: j.files.count > 1 ? first + "（共 \(j.files.count) 個檔案）" : first, paths: paths, size: j.total, peer: j.peer, at: Date().timeIntervalSince1970 * 1000)
            items.insert(it, at: 0)
            if items.count > 200 { items.removeLast(items.count - 200) }
            store()
            return dict(it)
        case "recv_list":
            let n = items.count
            items.removeAll { it in !it.paths.contains { fm.fileExists(atPath: docs.appendingPathComponent($0).path) } }      // 使用者在「檔案」App 裡刪掉的
            if n != items.count { store() }
            return items.map(dict)
        case "recv_delete":
            if let it = items.first(where: { $0.id == id }) {
                for p in it.paths { let u = docs.appendingPathComponent(p); if fm.fileExists(atPath: u.path) { try fm.removeItem(at: u) } }
                items.removeAll { $0.id == id }; store()
            }
            return true
        case "open_list":
            return open.map { ["id": $0.id, "name": $0.name, "size": $0.size] as [String: Any] }
        case "open_done":
            for i in args.compactMap({ $0 as? String }) { open.removeAll { o in if o.id == i { try? fm.removeItem(at: o.url.deletingLastPathComponent()); return true }; return false } }
            return true
        default: throw Err(m: "unknown command " + cmd)
        }
    }

    private func numbered(_ rel: String, _ n: Int) -> String {
        let s = rel as NSString, e = s.pathExtension
        return e.isEmpty ? rel + " (\(n))" : s.deletingPathExtension + " (\(n))." + e
    }
    private func dict(_ i: Item) -> [String: Any] { ["id": i.id, "name": i.name, "size": i.size, "peer": i.peer, "at": i.at] }
    private func store() { if let d = try? JSONEncoder().encode(items) { try? d.write(to: index, options: .atomic) } }

    func write(_ id: String, _ i: Int, _ off: UInt64, _ d: Data) throws {
        lock.lock(); defer { lock.unlock() }
        guard let j = jobs[id], j.files.indices.contains(i) else { throw Err(m: "這次傳送已取消") }
        guard j.got[i] == Int64(off), j.got[i] + Int64(d.count) <= j.files[i].size else { throw Err(m: "檔案順序不正確") }
        let h = try FileHandle(forWritingTo: work.appendingPathComponent(id).appendingPathComponent(j.files[i].rel))
        defer { try? h.close() }
        try h.seek(toOffset: off); try h.write(contentsOf: d)
        jobs[id]!.got[i] += Int64(d.count)
    }

    /// 收到的檔案實際位置（資料夾會展開成裡面的檔案；太多就整個資料夾一起）
    func urls(_ id: String) -> [URL] {
        lock.lock(); defer { lock.unlock() }
        guard let it = items.first(where: { $0.id == id }) else { return [] }
        let tops = it.paths.map { docs.appendingPathComponent($0) }.filter { fm.fileExists(atPath: $0.path) }
        var out: [URL] = []
        for t in tops {
            var isDir: ObjCBool = false
            fm.fileExists(atPath: t.path, isDirectory: &isDir)
            if !isDir.boolValue { out.append(t); continue }
            guard let en = fm.enumerator(at: t, includingPropertiesForKeys: [.isRegularFileKey]) else { continue }
            for case let u as URL in en where (try? u.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true { out.append(u) }
        }
        return out.count > 100 ? tops : out
    }

    // ---------------------------------------------------------------- 從其他 App 分享過來
    func opened(_ u: URL) -> Bool {
        guard u.isFileURL else { return false }
        lock.lock(); defer { lock.unlock() }
        let ok = u.startAccessingSecurityScopedResource()
        defer { if ok { u.stopAccessingSecurityScopedResource() } }
        let id = UUID().uuidString, dst = share.appendingPathComponent(id).appendingPathComponent(u.lastPathComponent)
        do {
            try fm.createDirectory(at: dst.deletingLastPathComponent(), withIntermediateDirectories: true)
            try fm.copyItem(at: u, to: dst)
            if u.path.contains("/Documents/Inbox/") { try? fm.removeItem(at: u) }          // 系統替我們放的暫存副本
            var isDir: ObjCBool = false
            fm.fileExists(atPath: dst.path, isDirectory: &isDir)
            guard !isDir.boolValue else { try? fm.removeItem(at: dst.deletingLastPathComponent()); return false }
            let n = (try fm.attributesOfItem(atPath: dst.path)[.size] as? NSNumber)?.int64Value ?? 0
            open.append((id, u.lastPathComponent, dst, n))
            return true
        } catch { NSLog("[open] %@", error.localizedDescription); return false }
    }
    func readOpened(_ id: String, _ off: UInt64, _ n: Int) -> Data? {
        lock.lock(); let o = open.first { $0.id == id }; lock.unlock()
        guard let o, let h = try? FileHandle(forReadingFrom: o.url) else { return nil }
        defer { try? h.close() }
        do { try h.seek(toOffset: off); return try h.read(upToCount: n) ?? Data() } catch { return nil }
    }
}
