// 画面が使う API の型。HTTP の型は API（Pydantic）から生成した generated.ts に
// 契約書（docs/api-contract.md）の名前を付け直すだけにし、形を手で書かない
// （手書きの写しは、片方だけ直したずれに型チェックでも気づけないため。ADR-0012）。
// API の型を変えたら `npm run generate:api-types` で generated.ts を作り直す。
import type { components } from './generated';

type Schemas = components['schemas'];

export type Conversation = Schemas['ConversationOut'];
export type Approval = Schemas['ApprovalOut'];
export type FileMeta = Schemas['FileOut'];
export type FilePurpose = FileMeta['purpose'];
export type Message = Schemas['MessageOut'];
export type Role = Message['role'];
export type ConversationDetail = Schemas['ConversationDetail'];
export type HealthResponse = Schemas['HealthResponse'];

// --- リクエストボディ --------------------------------------------------------

export type CreateConversationRequest = Schemas['CreateConversationRequest'];
export type SendMessageRequest = Schemas['SendMessageRequest'];
export type DecideApprovalsRequest = Schemas['DecideApprovalsRequest'];
export type ApprovalDecision = DecideApprovalsRequest['decisions'][number];

// --- SSE イベント ------------------------------------------------------------
// イベントの形は OpenAPI に出ないので、ここだけは契約書に合わせて手で書く。
// event 名ごとに data の形が異なるため、判別可能なユニオンとして表現する。
// api/client.ts のパーサはこの型に沿って event/data を組み立てる。

export type DoneEventData = Message & { title: string };

// クライアントが「再試行を勧めるか」を判断するための分類。
// model_overloaded / rate_limited は再送で直る見込みがあり、
// model_unavailable / internal は設定やサーバ側の問題なので再送しても直らない。
export type ErrorCode = 'model_overloaded' | 'rate_limited' | 'model_unavailable' | 'internal';

export type ErrorEventData = {
  message: string; // サーバ側でユーザー向け日本語に変換済み。そのまま表示してよい
  code: ErrorCode;
};

export type DeltaEventData = {
  text: string;
};

export type ChatStreamEvent =
  | { event: 'user'; data: Message }
  | { event: 'delta'; data: DeltaEventData }
  | { event: 'done'; data: DoneEventData }
  | { event: 'error'; data: ErrorEventData };
