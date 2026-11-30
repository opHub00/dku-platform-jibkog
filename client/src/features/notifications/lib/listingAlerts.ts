import type { Listing } from "@/types";
import type { AppNotification } from "@/data/notifications";
import { formatDay } from "@/features/catalog/lib/noticeText";
import { formatWonShort } from "@/features/presale/lib/format";

/** 매물 소식 한 줄. 누르면 listing 상세로 간다 */
export type ListingAlert = AppNotification & { listing?: Listing };

/**
 * 홈 "맞춤 알림"과 알림 화면의 매물 소식을 실제 데이터로 만든다.
 * - 청약: 접수 중이거나 곧 시작하는 공고(가장 빠른 순)
 * - 거래: 최근 등록된 분양권 매물(서버가 최신순으로 준다)
 * 시스템 공지는 data/notifications.ts의 문구를 그대로 쓴다.
 */
export function buildListingAlerts(listings: Listing[], max = 8): ListingAlert[] {
  const notices = listings
    .filter((item) => item.notice && item.notice.status !== "closed")
    .sort((a, b) => (a.notice?.applicationsOpenOn ?? "").localeCompare(b.notice?.applicationsOpenOn ?? ""))
    .map((item): ListingAlert => {
      const notice = item.notice;
      const open = notice?.status === "open";
      return {
        id: 0,
        category: "listing",
        dot: "sand",
        title: open ? "청약 접수가 진행 중이에요" : "청약 일정이 곧 시작돼요",
        detail: notice ? `${item.title} · ${open ? `${formatDay(notice.applicationsCloseOn)} 마감` : `${formatDay(notice.applicationsOpenOn)} 시작`}` : item.title,
        time: item.date,
        listing: item,
      };
    });
  const trades = listings
    .filter((item) => item.type === "trade" && item.presale?.status === "selling")
    .map((item): ListingAlert => ({
      id: 0,
      category: "listing",
      dot: "green",
      title: "새 거래가 올라왔어요",
      detail: `${item.title} · 프리미엄 ${formatWonShort(item.presale?.premium ?? 0)}`,
      time: item.date,
      listing: item,
    }));
  // 거래 → 청약 순으로 번갈아 보여준다(홈에는 앞의 두 줄만 나온다)
  const merged: ListingAlert[] = [];
  for (let i = 0; merged.length < max && (i < trades.length || i < notices.length); i++) {
    if (trades[i]) merged.push(trades[i]);
    if (notices[i] && merged.length < max) merged.push(notices[i]);
  }
  return merged.map((item, index) => ({ ...item, id: index + 1 }));
}
