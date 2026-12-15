export type Sentiment = "positive" | "neutral" | "negative";
export type RecordType = "article" | "post" | "comment" | "conversation_path";
export interface FilterState {
  sourceType: RecordType | null;
  eventId: string | null;
  dateRange: [string, string] | null;
  topicId: string | null;
  group: string | null;
  keyword: string | null;
  sentiment: Sentiment | null;
  communityPair: [string, string] | null;
}
export interface CommentRow {
  record_id: string;
  subreddit: string;
  text: string;
  sentiment: Sentiment | null;
}
export interface DocumentRow extends CommentRow {
  source_id: string;
  source_role: "mock" | "course_primary" | "supplementary_reference";
  record_type: RecordType;
  created_utc: number | null;
  text_kind: string;
  docId: string;
  communityId: string;
  date: string | null;
  topicId: string | null;
  tokenCount: number;
}
export interface Interaction {
  interactionId: string;
  sourceCommunityId: string;
  targetCommunityId: string;
  date: string | null;
  type: string;
  evidenceDocId: string | null;
}
export interface Dataset {
  documents: DocumentRow[];
  terms: { docId: string; term: string; count: number }[];
  communities: { communityId: string; name: string; group: string }[];
  interactions: Interaction[];
}
