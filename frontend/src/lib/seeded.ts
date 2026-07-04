/**
 * Deterministic pseudo-random helpers, ported 1:1 from the original HTML.
 * Same seed → same sequence, so generated lists are stable across renders
 * (important: React would otherwise reshuffle fake data on every mount).
 *
 * When the real backend lands, the *_pool generators below get deleted and
 * the api/* services return server rows instead.
 */

export type Rng = () => number;

export function seeded(seed: number): Rng {
  let s = seed;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
}

export function pick<T>(rng: Rng, arr: readonly T[]): T {
  return arr[Math.floor(rng() * arr.length)];
}

export function ri(rng: Rng, min: number, max: number): number {
  return Math.floor(rng() * (max - min + 1)) + min;
}

export const SURNAMES = [
  "Nguyen", "Tran", "Pham", "Le", "Vu", "Hoang", "Zhang", "Wang", "Li",
  "Liu", "Chen", "Sato", "Tanaka", "Suzuki", "Tashkentov", "Yusupov",
  "Battulga", "Ganzorig", "Ivanov", "Petrov",
] as const;

export const GIVEN = ["V.", "M.", "T.", "W.", "Y.", "K.", "J.", "R.", "S.", "H.", "N.", "A."] as const;

export const NATIONS = [
  "베트남", "중국", "우즈베키스탄", "몽골", "일본",
  "카자흐스탄", "러시아", "태국", "인도네시아",
] as const;

export const DEPTS = [
  "경영학과", "컴퓨터공학과", "호텔경영학과", "전자공학과", "국제통상학과",
  "간호학과", "디자인학과", "관광학과", "정보통신공학과", "법학과",
] as const;

export const TOPIK = ["1급", "2급", "3급", "4급", "5급"] as const;

export const PROFS = [
  "이정훈 교수", "박서연 교수", "김도윤 교수", "최은서 교수", "정민재 교수", "한지우 교수",
] as const;

export const STAFF = ["국제처 김담당", "국제처 이담당", "국제처 박담당", "국제처 최담당"] as const;

export function studentName(rng: Rng): string {
  return `${pick(rng, SURNAMES)} ${pick(rng, GIVEN)}`;
}

export function studentId(rng: Rng, i: number): string {
  return "20" + ri(rng, 21, 26) + String(1000 + i).slice(-4);
}

export function genDate(rng: Rng, fromMonth: number, toMonth: number): string {
  return (
    "2026." +
    String(ri(rng, fromMonth, toMonth)).padStart(2, "0") +
    "." +
    String(ri(rng, 1, 28)).padStart(2, "0")
  );
}
