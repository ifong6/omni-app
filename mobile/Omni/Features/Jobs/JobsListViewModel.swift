import Foundation
import Observation

/// Rows for one jobs list: a 工作 tile's list (`JobsTileListView`) or the grid's search
/// results. Stages and groups come from the server (`Endpoints.jobsPage`).
@MainActor @Observable final class JobsListViewModel {
    var query: JobsQuery
    private(set) var page: JobsPageResponse?
    private(set) var hasLoaded = false
    var error: APIError?
    private(set) var deletingIds: Set<String> = []
    private(set) var updatingIds: Set<String> = []

    init(query: JobsQuery = JobsQuery()) {
        self.query = query
    }

    var isSearching: Bool { !query.trimmedSearch.isEmpty }

    /// Rows per group, in the server's order.
    var sections: [(group: JobsPageGroup, items: [JobsPageItem])] {
        guard let page else { return [] }
        return page.groups.map { g in (g, page.items.filter { $0.group == g.id }) }
    }

    func load(api: APIClient) async {
        let q = query
        do {
            let p = try await api.send(Endpoints.jobsPage(q))
            guard q == query else { return }   // a newer query is on its way
            page = p
            error = nil
            hasLoaded = true
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { self.error = e; hasLoaded = true }
        }
    }

    func delete(_ item: JobsPageItem, api: APIClient) async {
        deletingIds.insert(item.id)
        defer { deletingIds.remove(item.id) }
        do {
            _ = try await api.send(Endpoints.deleteJob(id: item.id))
            Haptics.success()
            await load(api: api)
        } catch {
            fail(error)
        }
    }

    /// 「客戶已簽回」: the client signed the quotation back → ACCEPTED, the job moves to 進行中.
    func markClientSigned(_ item: JobsPageItem, api: APIClient) async {
        guard let quoNo = item.quoNo else { return }
        updatingIds.insert(item.id)
        defer { updatingIds.remove(item.id) }
        do {
            _ = try await api.send(Endpoints.updateQuotationStatus(quoNo: quoNo, to: .accepted))
            Haptics.success()
            await load(api: api)
        } catch {
            fail(error)
        }
    }

    private func fail(_ error: Error) {
        let e = APIError.wrap(error)
        if !e.isCancellation {
            self.error = e
            Haptics.error()
        }
    }
}
