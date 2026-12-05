// GovOS shared type definitions.

export type DataTaxonomyType = 'FACT' | 'INTERPRETATION' | 'EXPLANATION' | 'RECOMMENDATION';

export type VerificationLevel = 'OFFICIALLY_VERIFIED' | 'UNDER_VERIFICATION' | 'SUPERSEDED';

export interface DataProvenance {
  id: string;
  documentTitle: string;
  officialUrl: string;
  pageNumber?: number;
  clauseNumber?: string;
  publishedDate: string;
  verifiedDate: string;
  verifiedBy: string;
  taxonomyType: DataTaxonomyType;
  verificationLevel: VerificationLevel;
  excerptText?: string; // Direct quoted legal text from official gazette
  /** Identity of what this cites (URL, page, clause, words); the same evidence keeps it from the
   *  canonical record to the page. Set by the exam builder; authored records may omit it. */
  evidenceId?: string;
  /** DIRECT: the value is in the cited words. RECONCILED: a later official statement replaced
   *  an earlier one (see supersedes / supersededBy). DERIVED: GovOS computed it (see derivation). */
  evidenceType?: EvidenceType;
  /** The authority that published the cited document. */
  authorityName?: string;
  /** On a governing statement: the earlier statements it replaced. */
  supersedes?: DataProvenance[];
  /** On a replaced statement: the statement that governs in its place. */
  supersededBy?: DataProvenance;
  /** On a derived value: how GovOS computed it, and the evidence of every input. */
  derivation?: { method: string; inputs: DataProvenance[] };
  /** Set where a value is shown with this provenance but its quoted words do not contain it:
   *  the value as displayed. Such a provenance is never presented as direct or verified. */
  claimNotInQuote?: string;
}

export type EvidenceType = 'DIRECT' | 'RECONCILED' | 'DERIVED';

export interface CorrigendumNotice {
  id: string;
  title: string;
  noticeNumber: string;
  publishedDate: string;
  effectiveDate: string;
  summary: string;
  pdfUrl: string;
  status: 'ACTIVE' | 'SUPERSEDED';
  diffSummary: string;
  /** The statement that made the change, with the statement it replaced linked. */
  provenance?: DataProvenance;
}

export interface ImportantDate {
  id: string;
  /** OTHER: a milestone the notice printed under a label no specific member names. */
  type: 'NOTIFICATION' | 'APPLICATION_OPEN' | 'APPLICATION_CLOSE' | 'CORRECTION_WINDOW' | 'ADMIT_CARD' | 'EXAM_TIER1' | 'EXAM_TIER2' | 'ANSWER_KEY' | 'RESULT' | 'INTERVIEW' | 'OTHER';
  label: string;
  dateTimeStr: string;
  timezone: string;
  isTentative: boolean;
  status: 'AVAILABLE' | 'NOT_YET_ANNOUNCED' | 'SUPERSEDED';
  provenance: DataProvenance;
  /** On a superseded date: the id of the date that governs in its place. */
  supersededBy?: string;
  /**
   * Examination dates only, set by the exam builder. STATED: the date's own evidence names its
   * stage ("Schedule of Main Examination"), and `type` is that stage's tier. NEEDS_REVIEW: the
   * evidence names no stage, so `type` is only the historical EXAM_TIER1 bucket and must not be
   * presented as "the first stage". Absent on authored records, whose types a person assigned.
   */
  stageAssociation?: 'STATED' | 'NEEDS_REVIEW';
  /** The authority's own words for the stage, where the evidence named one. */
  stageLabel?: string;
  /**
   * A date the authority printed without a day ("May/June 2024", "August-September, 2026"),
   * shown exactly as printed. `dateTimeStr` then holds the last day of that range and is used
   * only to order the timeline; it is never displayed and never counted down to.
   */
  displayWhen?: string;
}

export interface PostRequirement {
  id: string;
  postName: string;
  department: string;
  ministry?: string;
  payLevel: string;
  payScale: string;
  gradePay?: number;
  /**
   * The classification the authority printed, in its own words — "Group 'A'",
   * "Group B (Non-Gazetted)", or empty where the notice does not state one.
   *
   * This was a required union of four values, which left no way to record a post whose
   * Group its notice does not print — the type forced a choice between omitting the post
   * and asserting a classification the document never stated. One record takes the second
   * option today, assigning Group A to three services their notice leaves unclassified
   * (see `upscGroupA`), on provenance marked UNDER_VERIFICATION. Widening the type removes
   * the need to choose: an unstated classification is now simply empty.
   */
  classification: string;
  /**
   * Whether an official document states this classification is not held here but in
   * `CLASSIFICATION_CONFIRMED` (data.ts), keyed by post id: a post's own `provenance`
   * usually covers several fields at once, so it cannot answer for this one alone.
   */
  minAge: number;
  maxAge: number;
  specialQualification?: string;
  /** Conditions the notice attaches to this post, in its own words (a machine-read exam's rows). */
  postConditions?: string[];
  physicalRequired?: boolean;
  physicalNote?: string;
  colorBlindnessAllowed?: boolean;
  natureOfWork?: string;
  ruleGroup?: RuleGroup;
  provenance: DataProvenance;
}

/**
 * One eligibility condition as the notice states it. The qualification rules are what the eligibility
 * engine checks a candidate against -- a post's own `ruleGroup` where it has one, else the exam's
 * `globalRuleGroup` -- and nothing else: there is no default degree.
 *
 *   DEGREE_REQUIRED       ruleValue: the qualifications the notice accepts; read as the educational
 *                         level they share (a Class 12 post accepts a graduate).
 *   BRANCH_SPECIALIZATION ruleValue: the subjects the degree must be in, or include.
 *   PERCENTAGE_MIN        ruleValue: the minimum percentage, in `subject` at `level` where stated.
 *   APPEARING_ALLOWED     the notice lets a candidate appearing in the final year of `ruleValue` (a
 *                         qualification) apply, on the condition in `statedAs`. Absent: not stated.
 *   STATED_CONDITION      a condition GovOS cannot check from a profile (a language at matriculation
 *                         level, say), in the notice's words in `statedAs`; it leaves the post undetermined.
 */
export interface EligibilityRule {
  id: string;
  ruleType: 'AGE_MIN' | 'AGE_MAX' | 'DOB_CUTOFF' | 'DEGREE_REQUIRED' | 'BRANCH_SPECIALIZATION' | 'PERCENTAGE_MIN' | 'NATIONALITY' | 'CATEGORY_RELAXATION'
    | 'APPEARING_ALLOWED' | 'STATED_CONDITION';
  operator: '>=' | '<=' | '=' | 'IN' | 'BETWEEN';
  ruleValue: string | number | string[];
  category: 'GENERAL' | 'OBC' | 'SC' | 'ST' | 'PwBD' | 'EWS';
  /** PERCENTAGE_MIN: the subject the percentage is in. */
  subject?: string;
  /** PERCENTAGE_MIN: the level it is measured at. */
  level?: ExamQualificationLevel;
  /** The notice's own words for the condition, where the rule needs them shown. */
  statedAs?: string;
  provenance: DataProvenance;
}

/**
 * One age relaxation exactly as an authority published it.
 *
 * Both printed forms are kept because authorities use both and converting between them
 * needs the base limit plus arithmetic nobody published: `years` is an increment on the
 * upper limit ("relaxable by 5 years"), `maximumAge` is the limit itself ("the upper age
 * limit for X is 40 years").
 *
 * `category` is the authority's own wording, not a code. `NOT_PUBLISHED` is used where a
 * notice states that a group receives no relaxation, which is a fact about the authority
 * and different from the platform simply not having one.
 */
export interface AgeRelaxationEntry {
  category: string;
  years?: number;
  maximumAge?: number;
  condition?: string;
  /** Present only where the authority scoped the relaxation to one post. */
  appliesToPostId?: string;
  status: 'VERIFIED' | 'NEEDS_REVIEW' | 'NOT_PUBLISHED';
  provenance: DataProvenance;
}

export interface RuleGroup {
  id: string;
  operator: 'AND' | 'OR';
  rules: EligibilityRule[];
  childGroups?: RuleGroup[];
}

/**
 * The subject a syllabus topic belongs to, in its authority's own words. The names listed are the
 * authored exams' (SSC CGL's six sections, then UPSC's areas) and stay for completion; any other
 * authority's subject is a string too, so a new exam records its own subjects without a change here
 * (a machine-read exam always did, at runtime, while the type pretended otherwise).
 */
export type SyllabusSubject =
  | 'Quantitative Aptitude' | 'Reasoning & General Intelligence' | 'English Comprehension'
  | 'General Awareness' | 'Computer Proficiency' | 'Statistics'
  | 'History & Culture' | 'Geography' | 'Polity & Governance' | 'Economy'
  | 'Environment & Ecology' | 'Science & Technology' | 'Current Affairs'
  | 'CSAT (Aptitude & Reasoning)' | 'Ethics, Integrity & Aptitude' | 'Essay & Answer Writing'
  | 'International Relations & Security' | 'Optional Subject' | 'Indian Language & English (Qualifying)'
  | (string & {});

/**
 * One node of a syllabus as its authority published it, at whatever depth that is.
 *
 * Part → Paper → Topic, Tier → Part → Section → Topic, or a single list of subjects: all
 * of them are this shape at different depths, so no exam's syllabus has to be flattened
 * into another's. `levelLabel` is the authority's own word for the level.
 *
 * Children are absent where the authority named something and did not publish what is in
 * it. That is a fact about the document, and it is never filled in: a subject with no
 * published topics renders as a subject with no topics.
 *
 * Produced by the exam builder from that exam's own documents (`tools/exam_builder`), and
 * never shared between exams.
 */
export interface ExamSyllabusNode {
  id: string;
  title: string;
  /** "Paper", "Part", "Section", "Unit", "Subject", "Topic" — whatever the source used. */
  levelLabel?: string;
  order?: number;
  /** VERIFIED | NEEDS_REVIEW | NOT_PUBLISHED | NOT_EXTRACTED. */
  status?: string;
  /** The description the authority wrote after the entry's own name. */
  note?: string;
  /** What this entry belongs to, where the source says: a paper, a stage, a section. */
  scope?: { kind: string; label: string }[];
  provenance?: DataProvenance;
  children?: ExamSyllabusNode[];
}

export interface SyllabusTopic {
  id: string;
  subject: SyllabusSubject;
  /** The stage the topic belongs to, as the exam's own stage labels name it (ExamStage.tier is a
   *  string for the same reason); TIER_1 / TIER_2 / BOTH are the authored exams' values. */
  tier: 'TIER_1' | 'TIER_2' | 'BOTH' | (string & {});
  topicName: string;
  parentId?: string;
  subtopics?: string[];
  weightagePercentage: number;
  avgQuestions: number;
  isHighYield: boolean;
  officialProvenance: DataProvenance;
  weightageProvenance?: DataProvenance;
  /** Set when a verifier changed this topic at runtime; names the notice it came from. */
  revision?: {
    id: string;
    kind: 'ADD' | 'AMEND';
    noticeTitle?: string | null;
    noticeUrl?: string | null;
    noticeDate?: string | null;
    appliedAt: string;
    appliedBy: string;
  };
}

/**
 * One node of an exam's published structure, at whatever depth its authority uses.
 *
 * Stage -> Paper -> Section, Stage -> Subject and Stage alone are the same shape at
 * different depths, so no exam has to be flattened into another's. Every measurable is
 * optional because "not printed" has to survive: a zero renders as a claim.
 *
 * Produced by the exam builder from that exam's own documents (`tools/exam_builder`), and
 * never shared between exams.
 */
export interface ExamPatternNode {
  id: string;
  /** STAGE | PAPER | SUBJECT | SECTION | PART | OTHER, structural, never an exam's names. */
  level: string;
  /** The authority's own word for this level: "Tier", "Phase", "Paper", "Session". */
  levelLabel?: string;
  name: string;
  /** The authority's own identifier: "Tier-I", "Paper-II", "Section-III". */
  code?: string;
  order?: number;
  status?: string;
  questions?: number;
  marks?: number;
  durationMinutes?: number;
  marksPerQuestion?: number;
  negativeMarking?: string;
  negativeMarkPerWrong?: number;
  negativeFractionOfMarks?: number;
  qualifying?: {
    asPrinted?: string;
    qualifyingOnly?: boolean;
    countsTowardsMerit?: boolean;
    minimumMarks?: number;
    minimumPercent?: number;
    byCategory?: { label: string; minimumMarks?: number }[];
  };
  languages?: string[];
  mode?: string;
  questionType?: string;
  sectionalTiming?: boolean;
  durationVariants?: { minutes?: number; asPrinted?: string; appliesTo?: string }[];
  /** Field names on this node that GovOS computed rather than read. */
  derived?: string[];
  /** For each derived field, the DERIVED evidence naming its inputs. */
  derivedEvidence?: Record<string, DataProvenance>;
  /** Field names read but not established; the UI says so rather than showing them plain. */
  underReview?: string[];
  note?: string;
  provenance?: DataProvenance;
  children?: ExamPatternNode[];
}

export interface ExamStage {
  id: string;
  stageNumber: number;
  stageName: string;
  /**
   * The record's own label for the stage. Deliberately a string: TIER_1 and TIER_2 are one
   * authority's vocabulary, and an exam with phases, sessions or a single paper has to be
   * able to say so. Existing records keep their values and nothing that reads them changes.
   */
  tier: string;
  durationMinutes: number;
  totalQuestions: number;
  totalMarks: number;
  negativeMarking: string;
  mode: string;
  qualifyingNature: string;
  /**
   * Figures the source did not state. A machine-acquired exam's stages are projected from
   * its pattern tree; a figure the tree does not carry is 0 here *and* named in this list, so
   * a consumer prints "not stated" instead of "0 marks".
   */
  unstatedFields?: string[];
  /** 'patternTree' when this stage is a compatibility projection of the authoritative tree. */
  derivedFrom?: string;
  /** The marks the merit is counted on, where the notice says it is fewer than `totalMarks` (a stage
   *  with qualifying sections). Absent: the merit is on `totalMarks`. */
  meritMarks?: number;
  /** A qualifying skill test this stage holds, as the authority states it. Its presence is the only
   *  thing that gives an exam a skill-test card; nothing is read from a stage's name. */
  skillTest?: SkillTestSpec;
  sections: {
    sectionName: string;
    modules: string[];
    questions: number;
    marks: number;
    durationMinutes: number;
    negativeMarking: string;
  }[];
  provenance: DataProvenance;
}

export interface QuestionOption {
  id: number;
  text: string;
}

export interface ShortcutTrick {
  name: string;
  formula?: string;
  /** Long-form prose explanation of the trick. Optional: some entries use `trickSteps` instead. */
  explanation?: string;
  /** Condensed one-line form of the trick, used by the animated shortcut cards. */
  trickSteps?: string;
  timeSaved: string;
}

export interface TechnicalTermDefinition {
  term: string;
  meaning: string;
}

export interface DetailedExplanation {
  simpleExplanation: string;
  coreConcept: string;
  technicalTerms?: TechnicalTermDefinition[];
  stepByStepMethod: string[];
  shortcutTrick?: ShortcutTrick;
  eliminationStrategy?: string;
  crucialTakeaway: string;
}

export interface PracticeQuestion {
  id: string;
  topicId: string;
  subject: string;
  topicName: string;
  tier: 'TIER_1' | 'TIER_2';
  shiftInfo: string;
  questionType:
    | 'OFFICIAL_PYQ'
    | 'USER_SUBMITTED'
    | 'GOVOS_CREATED'
    | 'AI_GENERATED'
    | 'CUSTOM_AI_GENERATED'
    | 'SECTIONAL_MOCK'
    | 'TOPIC_DRILL'
    | 'REFERENCE_SOURCE';
  questionText: string;
  options: QuestionOption[];
  correctOptionIndex: number;
  explanation: string;
  detailedExplanation?: DetailedExplanation;
  year?: number;
  difficulty: 'EASY' | 'MEDIUM' | 'HARD' | 'ADAPTIVE';
  provenance: DataProvenance;
}

export interface CutoffEntry {
  year: number;
  category: string;
  /** The first stage's cut-off, where the source labels it so (authored SSC-style tables). */
  tier1Cutoff?: number;
  /**
   * A cut-off in its own terms, for any exam: the figure, the stage it belongs to, the post
   * and the kind of cut-off, exactly as recorded. Never relabelled as a Tier-1 figure.
   */
  value?: number;
  stage?: string;
  post?: string;
  cutoffType?: string;
  tier2Cutoff?: number;
  postsEligible?: string;
  provenance: DataProvenance;
}

/**
 * A skill test as the exam's own notice states it. Every field is optional except the name, because
 * authorities print different amounts: the Results engine renders what is here and says what is not,
 * and never fills a gap from another exam.
 */
export interface SkillTestSpec {
  /** The authority's own name for it. */
  name: string;
  description?: string;
  /** True: qualifying only (not counted for the merit); false: counted; absent: not stated. */
  qualifying?: boolean;
  durationMinutes?: number;
  /** What the candidate must do, in the notice's words. */
  requirements?: string[];
  /** The sections of this stage that make up the test, by `sectionName`; the stage's other
   *  sections are the ones its merit is counted on. */
  sectionNames?: string[];
  /** What is measured and the standard that qualifies; absent where the notice states none. */
  metrics?: SkillTestMetric[];
  provenance?: DataProvenance;
}

export interface SkillTestMetric {
  /** The name a candidate's figure is stored and read under (`MultiTierResultEntry.skillScores`, and
   *  the field a scorecard reading reports it as). */
  key: string;
  /** The authority's own name for what is measured. */
  label: string;
  /** What the figure is: "marks", "% errors", "words a minute". */
  unit: string;
  outOf?: number;
  /** Whether the standard is a minimum to reach or a maximum not to exceed. */
  direction: 'AT_LEAST' | 'AT_MOST';
  standard?: {
    /** As printed, by category; a candidate's category matches a row on any of its words. */
    byCategory: { categories: string[]; value: number }[];
    /** "All other categories", where the notice says so. */
    otherwise?: number;
    /** The notice prints a percentage of `outOf`, not a figure: the figure is computed and shown as such. */
    percentOfOutOf?: boolean;
    asPrinted: string;
    provenance?: DataProvenance;
  };
}

export interface MultiTierResultEntry {
  marks: number;
  category: string;
  source: string;
  declared?: string;
  examId?: string;
  examType?: 'SSC_CGL' | 'UPSC_CSE' | 'IBPS_PO' | 'APPSC' | 'GENERIC';
  // SSC specific
  tier1Marks?: number;
  tier2Marks?: number;
  /** Kept only so entries stored before `skillScores` still read; new entries use `skillScores`. */
  computerKnowledgeMarks?: number;
  destMistakesPercent?: number;
  /** The candidate's figure for each of the exam's skill-test metrics, by `SkillTestMetric.key`. */
  skillScores?: Record<string, number>;
  // UPSC specific
  upscPrelimsGs1Marks?: number;
  upscPrelimsCsatMarks?: number;
  upscMainsWrittenMarks?: number;
  upscInterviewMarks?: number;
  upscFinalTotalMarks?: number;
  allocatedService?: string;
  // IBPS specific
  ibpsPrelimsMarks?: number;
  ibpsMainsMarks?: number;
  ibpsInterviewMarks?: number;
  ibpsFinalScore?: number;
  // Common metadata
  examYear?: number;
  rollNumber?: string;
  candidateName?: string;
  allocatedPost?: string;
}

export interface InAppChapter {
  chapterTitle: string;
  contentMarkdown: string;
}

/**
 * A question taken from an authority's own published question paper.
 *
 * Three rules this type exists to enforce:
 *   - `examId` is the exact register id and is stored on the record. A question's exam is never
 *     inferred from its subject, its wording, its paper title or the screen it is shown on.
 *   - `officialAnswerKey` is `null` wherever the authority has not published a key. It is never
 *     filled in by inference — an unkeyed question is shown unkeyed, or not shown at all.
 *   - `provenance` names the exact document and page, so every item can be checked against the
 *     original before it is trusted.
 */
/**
 * Which paper, exactly.
 *
 * Exam plus year identifies a *cycle*, not a paper: a cycle holds many papers, a paper may
 * be sat in several shifts and printed in several languages, and an answer key belongs to
 * exactly one of them. Every part beyond `examId` is optional because authorities label
 * differently — what is not optional is that the parts an authority *did* print are kept,
 * because they are what stops one paper's key reaching another paper's questions.
 */
export interface ExamPaperIdentity {
  examId: string;
  cycle?: string;
  stage?: string;
  paper?: string;
  subject?: string;
  language?: string;
  setCode?: string;
  session?: string;
  /** The identity in the authority's own terms, for display. */
  describe: string;
}

/**
 * A question paper the authority itself published, as an entry in its own catalogue.
 *
 * `contentsStatus` is the honest part: a paper published as an image scan cannot be read
 * into questions without OCR, and OCR of a scanned booklet loses word spacing and misreads
 * option labels. Such a paper is catalogued with its exact identity and a note saying why
 * its questions are absent — which is a different claim from the authority publishing none.
 */
export interface ExamOfficialPaper {
  id: string;
  identity: ExamPaperIdentity;
  title: string;
  url: string;
  status?: string;
  /** VERIFIED | NEEDS_REVIEW | NOT_PUBLISHED | NOT_EXTRACTED for the paper's contents. */
  contentsStatus?: string;
  contentsNote?: string;
  provenance?: DataProvenance;
}

/**
 * An official answer key, bound to the exact paper it answers.
 *
 * `entries` is empty wherever an authority announces a key and serves it only to each
 * candidate through their own login: the key exists, its paper is exact, and its answers
 * are not public. GovOS never supplies the missing answers from anywhere — not from another
 * shift, not from another year, not from a coaching site, not from inference.
 */
export interface ExamAnswerKey {
  id: string;
  identity: ExamPaperIdentity;
  /** PROVISIONAL | FINAL | REVISED | UNSPECIFIED, as the authority calls it. */
  kind: string;
  url: string;
  status?: string;
  /** OFFICIAL_VERIFIED | SECONDARY_UNVERIFIED | NEEDS_REVIEW | NOT_PUBLISHED. */
  sourceStatus?: string;
  publishedAt?: string;
  windowOpens?: string;
  windowCloses?: string;
  access?: string;
  /** The id of the key this one supersedes, for the same paper. Never an overwrite. */
  revises?: string;
  note?: string;
  entries?: {
    questionNumber: string;
    accepted: string[];
    value?: string;
    status: string;
  }[];
  provenance?: DataProvenance;
}

export interface OfficialPaperQuestion {
  id: string;
  /** The exact exam this belongs to. Only that exam's engine may load it. */
  examId: string;
  /** The paper it was printed in, as the authority names it. */
  paperName: string;
  paperYear: number;
  stage: 'PRELIMS' | 'MAINS';
  section?: string;
  questionNumber: number;
  /** The question as printed. English text only; bilingual papers keep their English side. */
  promptEnglish: string;
  marks: number;
  /**
   * DESCRIPTIVE papers have no option key and are not machine-scored — that is how the
   * authority marks them too, so GovOS does not invent a score for them.
   */
  answerFormat: 'DESCRIPTIVE' | 'MCQ';
  options?: string[];
  /** null when the authority has published no answer key. Never guessed. */
  officialAnswerKey: string | null;
  officialAnswerKeyNote?: string;
  provenance: DataProvenance;
}

export interface ResourceItem {
  id: string;
  title: string;
  subject:
    | 'Quantitative Aptitude'
    | 'English Comprehension'
    | 'Reasoning'
    | 'General Awareness & Static GK'
    | 'Current Affairs & Governance'
    | 'Banking & Financial Awareness'
    | 'Foundation Textbooks & Open Courses'
    | 'Computer & Typing'
    | 'Official Gazette'
    | 'History & Culture'
    | 'Geography & Environment'
    | 'Polity & Governance'
    | 'Economy'
    | 'Science & Technology'
    | 'Ethics, Essay & Answer Writing'
    | 'CSAT & Aptitude'
    | 'Previous Year Papers'
    | 'Optional Subjects'
    | 'Physics'
    | 'Chemistry'
    | 'Mathematics'
    | 'Architecture & Planning Aptitude'
    | 'Child Development & Pedagogy'
    | 'Languages'
    | 'Environmental Studies'
    | 'Social Studies';
  author: string;
  /** THIRD_PARTY: a page GovOS did not write and no authority published (a coaching portal, say). Never counted as official. */
  type: 'OFFICIAL_PDF' | 'OFFICIAL_PORTAL' | 'SIMPLIFIED_GUIDE' | 'RECOMMENDED_BOOK' | 'VIDEO_LECTURE' | 'ONLINE_TOOL' | 'THIRD_PARTY';
  resourceFormat: 'DIRECT_PDF' | 'YOUTUBE_COURSE' | 'YOUTUBE_CHANNEL' | 'INTERACTIVE_HANDBOOK' | 'ONLINE_TOOL' | 'OFFICIAL_PORTAL' | 'EXTERNAL_PAGE';
  url: string;
  directPdfUrl?: string;
  youtubeUrl?: string;
  youtubeEmbedId?: string;
  inAppHandbookContent?: {
    summary: string;
    chapters: InAppChapter[];
  };
  downloadFileName?: string;
  description: string;
  recommendedFor: string;
  rating?: string;
  officialTag?: string;
  provenance?: DataProvenance;
  /** Pinned to the "Start here" shelf at the top of the resource library. */
  isEssential?: boolean;
  /** Date (YYYY-MM-DD) the URL last returned a healthy HTTP response from GovOS's link check. */
  linkVerifiedDate?: string;
  /** What the resource is for, where a record states it. Otherwise `resourceRoleOf` reads it from the entry. */
  role?: ResourceRole;
}

/**
 * What a resource is for, by its content role -- the one vocabulary of
 * tools/exam_builder/discover.py (DocKind). Only STUDY_MATERIAL, LECTURE_VIDEO and PRACTICE_TOOL
 * reach the Resource Library; a notification, a question paper or a portal is shown in the
 * section it belongs to, whatever its file type.
 */
export type ResourceRole =
  | 'EXAM_PAGE' | 'NOTIFICATION' | 'CORRIGENDUM' | 'SYLLABUS' | 'EXAM_PATTERN' | 'QUESTION_PAPER'
  | 'ANSWER_KEY' | 'ADMIT_CARD' | 'RESULT' | 'APPLICATION_PORTAL' | 'CUTOFF' | 'CALENDAR'
  | 'OTR_PORTAL' | 'OFFICIAL_PORTAL' | 'APPLICATION_GUIDE' | 'EXAM_GUIDE' | 'EXAM_DAY_INSTRUCTIONS'
  | 'STUDY_MATERIAL' | 'LECTURE_VIDEO' | 'PRACTICE_TOOL' | 'DISCOVERY_SIGNAL' | 'UNKNOWN';

/** How far a discovered source may be trusted (tools/exam_builder/source_graph.py). Officiality is not trust. */
export type SourceClass = 'PRIMARY_OFFICIAL' | 'TRUSTED_SECONDARY' | 'SECONDARY' | 'DISCOVERY_ONLY' | 'UNVERIFIED';

/** One resource an authority walk found, as an exam's page may show it. */
export interface DiscoveredSourceItem {
  title: string;
  url: string;
  context: string;
  role: ResourceRole;
  /** tools/exam_builder/resource_roles.py SECTION_FOR_ROLE; null for a lead or an unclassified link. */
  section: 'OVERVIEW' | 'DATES' | 'APPLICATION' | 'PATTERN' | 'SYLLABUS' | 'RESOURCES' | 'PRACTICE' | 'ADMIT_CARD'
    | 'EXAM_DAY' | 'RESULTS' | 'CUTOFFS' | 'CORRIGENDA' | 'OFFICIAL_LINKS' | null;
  /** Plain words for a candidate: "Official source", "Trusted secondary source", ... */
  sourceLabel: string;
  sourceClass: SourceClass;
  status: string;
  /** False when GovOS could not open it; the link is still the authority's. */
  obtainable: boolean;
  foundOn: string;
  foundOnTitle: string;
  /** THIS_EXAM | THIS_EXAM_CYCLE_UNSTATED | THIS_EXAM_OTHER_CYCLE | OTHER_EXAM | NOT_THIS_EXAM | UNIDENTIFIABLE | '' */
  relation: string;
  /** Where the item's role came from: GovOS's rules, or only Claude's reading (never proof by itself). */
  roleFrom?: 'RULES' | 'CLAUDE';
  identity: { cycle?: string; stage?: string; paper?: string; session?: string };
  duplicateOf: string;
  label?: string;
  /** Who runs the host: its registered domain. */
  owner?: string;
  /** OWNED_BY_AUTHORITY | GOVERNMENT_HOST | LINKED_FROM_OFFICIAL | INDEPENDENT. A link from an
   *  official page is a relationship, never ownership. */
  relationship?: string;
}

/** A listing page of the authority's (old question papers, notifications, results), and what on it is this exam's. */
export interface DiscoveredRepository {
  title: string;
  url: string;
  role: ResourceRole;
  section: DiscoveredSourceItem['section'];
  sourceLabel: string;
  /** Only the items that name this exam (this cycle or another). */
  items: DiscoveredSourceItem[];
  itemCount: number;
  listedWithoutLink: string[];
  itemsForThisExam: number;
  status: string;
  note: string;
}

export interface DiscoverySearchState {
  /** FOUND_VERIFIED | FOUND_AMBIGUOUS | FOUND_UNREADABLE | NOT_FOUND_AFTER_DISCOVERY | SEARCH_INCOMPLETE | NOT_SEARCHED.
   *  NOT_FOUND_AFTER_DISCOVERY only when every relevant listing and item found was read. */
  state: string;
  reason: string;
  /** For SEARCH_INCOMPLETE / NOT_SEARCHED: how many relevant places were not read, by why
   *  (skipped_due_to_file_budget, skipped_due_to_script_rendering, ...). */
  notRead?: Record<string, number>;
}

/** GET /api/sources/exam/<id>: the latest authority walk, projected onto one exam. */
export interface DiscoveredSources {
  examId: string;
  state: 'DISCOVERED' | 'NOT_DISCOVERED';
  estate?: string;
  note?: string;
  runId?: string;
  authorityName?: string;
  discoveredAt?: string;
  repositories?: DiscoveredRepository[];
  portals?: DiscoveredSourceItem[];
  practicalGuidance?: DiscoveredSourceItem[];
  learning?: DiscoveredSourceItem[];
  searchStates?: Record<string, DiscoverySearchState>;
  exhaustive?: boolean;
  coverage?: {
    pagesFetched: number; officialResources: number; documentsFetched: number; skippedOutOfScope: number;
    listedWithoutLink: number; exhaustive: boolean; fetchFailures: number; unexplored: number; pagesWithoutLinks: number;
    /** Nodes found and not read, by why: skipped_due_to_file_budget, ..._page_budget, ..._depth, ... */
    skipped?: Record<string, number>;
  };
}

export type ResourceLinkStatus = 'HEALTHY' | 'REDIRECT' | 'BLOCKED' | 'BROKEN' | 'UNREACHABLE';

export interface ResourceLinkCheck {
  url: string;
  status: ResourceLinkStatus;
  httpCode: number;
  checkedAt: string;
}

// --- Live Source Research (Claude discovery; every candidate source is checked by the server) ---

/** How much a search result can be trusted, decided purely from its domain. */
export type ResearchTrustLevel = 'OFFICIAL' | 'TRUSTED_PUBLIC' | 'UNVERIFIED';

/** OFFICIAL keeps only candidates whose host the server classifies as official; WEB keeps any host (labelled by trust). */
export type ResearchMode = 'OFFICIAL' | 'WEB';

export type ResearchReviewStatus = 'PENDING_REVIEW' | 'REVIEWED' | 'PROMOTED' | 'REJECTED';

export interface ResearchFinding {
  id: number;
  runId: number;
  title: string;
  url: string;
  snippet: string;
  trustLevel: ResearchTrustLevel;
  score: number;
  publishedDate?: string | null;
  reviewStatus: ResearchReviewStatus;
  hasExtractedText?: boolean;
  extractedText?: string;
  createdAt?: string;
  /** What the server itself checked about this candidate source; null for runs made before Claude discovery. */
  discovery?: ResearchDiscoveryMeta | null;
}

/**
 * The deterministic checks the server ran on one candidate source Claude proposed. `whyRelevant` and
 * `authorityName` are Claude's words and are shown as such; everything else was measured by the server.
 */
export interface ResearchDiscoveryMeta {
  authorityName?: string | null;
  documentKind?: string | null;
  whyRelevant?: string | null;
  reachable?: boolean | null;
  httpStatus?: number | null;
  finalUrl?: string | null;
  finalTrust?: ResearchTrustLevel | null;
  identity?: string | null;
  reasons?: string[];
}

export interface ResearchRun {
  id: number;
  query: string;
  mode: ResearchMode;
  examId?: string | null;
  answer?: string | null;
  resultCount: number;
  createdAt: string;
  /** CLAUDE_DISCOVERY for a run made through Claude; LEGACY_SEARCH for one made by the earlier search provider. */
  engine?: string | null;
  jobId?: string | null;
  findings: ResearchFinding[];
}

export interface ResearchStatus {
  /** True when Claude is installed, signed in and enabled, so a discovery job can run. */
  available: boolean;
  engine: string;
  claude: ClaudeHealth;
  /** True when the server demands X-GovOS-Admin-Token for Trust Panel operations. */
  adminTokenRequired: boolean;
  officialDomains: string[];
  runCount: number;
  pendingReview: number;
}

/** A finished discovery run, as stored: the findings plus what the server rejected and why. */
export interface ResearchSearchResult {
  runId: number;
  query: string;
  mode: ResearchMode;
  examId?: string | null;
  engine?: string | null;
  jobId?: string | null;
  results: ResearchFinding[];
  /** Candidates Claude proposed that the server refused (bad syntax, unreachable, not official, duplicate). */
  rejected?: { url: string; reasons: string[] }[];
}

/**
 * One field-level fact extracted from a research finding by the rule-based validation layer
 * (RESEARCH_VALIDATION_DESIGN.md). A fact is one candidate value for one GovOS field of one
 * exam, from one source, with its evidence retained. Its `status` is the fact lifecycle —
 * distinct from a finding's `reviewStatus` — and `approved` is the only state that makes a
 * fact eligible for the existing promote gate. Nothing here publishes to GovOS on its own.
 */
export type ResearchFactStatus = 'pending' | 'validated' | 'conflicting' | 'rejected' | 'approved';

export interface ResearchFact {
  id: number;
  findingId: number;
  runId?: number | null;
  examId?: string | null;
  examName?: string | null;
  field: string;
  rawValue?: string | null;
  value?: string | null;
  valueType: 'DATE' | 'URL' | 'TEXT' | 'INTEGER' | 'ENUM';
  sourceUrl: string;
  sourceTitle?: string | null;
  /** OFFICIAL | HIGH | MEDIUM | LOW — the source tier, from the existing _classify_trust. */
  sourceType: string;
  evidence?: string | null;
  extractionRule?: string | null;
  confidence: number;
  status: ResearchFactStatus;
  validationNotes: string[];
  conflictGroup?: string | null;
  retrievedAt?: string | null;
  reviewedAt?: string | null;
}

export interface ResearchExtractResult {
  url: string;
  rawContent: string;
  chars: number;
  failed: boolean;
  /** SOURCE_FETCH_FAILURE or SCANNED_DOCUMENT: a statement about this fetch, never about the authority. */
  failure?: string;
  reason?: string;
}

/** Discriminated result so callers can render a setup notice instead of a generic error. */
export type ResearchOutcome<T> =
  | { ok: true; data: T }
  | { ok: false; error: string; setup?: string; claudeUnavailable?: boolean; status?: string };

// --- Claude CLI integration (server-side jobs; see CLAUDE_CLI_INTEGRATION.md) ---

/** What the server may say about Claude's readiness. Never a path, command line or account. */
export interface ClaudeHealth {
  enabled: boolean;
  installed: boolean;
  authenticated: boolean | null;
  ready: boolean;
  version: string;
  busy: boolean;
  /** An infrastructure state such as CLAUDE_DISABLED or CLAUDE_CLI_NOT_AUTHENTICATED; never a fact about an exam. */
  status: string;
  message: string;
  adminTokenRequired?: boolean;
}

export type ClaudeJobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED';

export interface ClaudeJob<R = any> {
  jobId: string;
  operation: string;
  examId?: string;
  cycle?: string;
  status: ClaudeJobStatus;
  stage: string;
  result: R | null;
  /** An infrastructure or validation category (CLAUDE_CLI_TIMEOUT, ANSWER_REJECTED…). Never a verdict on an exam. */
  errorCategory: string;
  errorMessage: string;
  templateVersion?: string;
  createdAt?: string;
  startedAt?: string;
  finishedAt?: string;
  retryCount?: number;
  maxRetries?: number;
  cancelRequested?: boolean;
  evidenceLinks?: any[];
  audit?: Record<string, any>;
  requestedBy?: string;
}

export interface ClaudeJobTicket {
  jobId: string;
  status: ClaudeJobStatus;
  deduplicated: boolean;
  pollUrl: string;
  /** Returned once to a candidate; it is the only way to read that job back. */
  token?: string;
}

export type ClaudeOutcome<T> =
  | { ok: true; data: T }
  | { ok: false; error: string; status?: string; fallback?: boolean; retryAfter?: number };

/**
 * One cited fact's state, decided on the server (tools/claude_cli/context.py fact_verification) by the
 * rule the Evidence panel applies (provenanceIsVerified + withClaim): VERIFIED only when the source is
 * OFFICIALLY_VERIFIED, has an address and a place, and its quoted words state the fact's own claim.
 */
export type FactVerification = 'VERIFIED' | 'UNSUPPORTED' | 'UNDER_VERIFICATION' | 'SUPERSEDED' | 'UNVERIFIED';
/** An answer: VERIFIED only when every fact it cites is. */
export type AnswerVerification = 'VERIFIED' | 'PARTLY_VERIFIED' | 'NOT_VERIFIED';

export interface ClaudeAnswerCitation {
  id: string;
  section: string;
  label: string;
  text: string;
  /** The exam record's own provenance for this fact, opened as Evidence. */
  provenance?: DataProvenance;
  /** What the fact asserts, in the forms its evidence may print it; the Evidence opens against it. */
  claim?: string[];
  verification?: FactVerification;
}

export interface ClaudeAnswerResult {
  answer: string;
  /** What Claude says it answered from. Not a verification: see `verification`. */
  basis: 'VERIFIED_DATA' | 'NOT_IN_RECORD' | 'NEEDS_CLARIFICATION';
  /** What GovOS can prove about the facts the answer cites. Absent (an older result): not verified. */
  verification?: AnswerVerification;
  uncertainty: 'NONE' | 'PARTIAL' | 'UNKNOWN';
  navigateTo: string;
  followUp: string;
  citations: ClaudeAnswerCitation[];
  label: string;
  engine: string;
  examId: string;
  factsSupplied: number;
  factsTruncated: boolean;
}

export interface ClaudePracticeQuestion {
  topic: string;
  stem: string;
  options: string[];
  correct_index: number;
  explanation: string;
  /** INDEPENDENT_SOLVE_AGREED: a second Claude call solved it without seeing the key and reached the same option. */
  answerCheck?: string;
}

/** Practice questions written by Claude for one verified syllabus topic. Never an official previous-year question. */
export interface ClaudePracticeResult {
  questions: ClaudePracticeQuestion[];
  dropped: string[];
  examId: string;
  topic: string;
  source: 'GOVOS_AUTHORED';
  generatedBy: 'CLAUDE_CLI';
  officialSource: false;
  label: string;
  answerCheck?: string;
}

export interface FAQItem {
  id: string;
  question: string;
  answer: string;
  officialClause: string;
  provenance: DataProvenance;
}

export interface OTRStep {
  stepNumber: number;
  title: string;
  portalUrl: string;
  instructions: string[];
  mandatoryFields: string[];
  commonMistakesToAvoid: string[];
  provenance?: DataProvenance;
}

export interface DocumentSpecification {
  documentType: string;
  dimensions: string;
  fileFormat: string;
  fileSize: string;
  rules: string[];
  sampleDescription: string;
  /** Where the rules above were read, for a machine-acquired exam. */
  provenance?: DataProvenance;
}

export interface CertificateValidityRule {
  category: 'OBC_NCL' | 'EWS' | 'SC_ST' | 'PwBD' | 'ESM';
  title: string;
  issuingAuthority: string[];
  financialYearValidity: string;
  crucialDate: string;
  officialAnnexure: string;
  keyConditions: string[];
}

export type RequirementProvenanceType = 
  | 'OFFICIAL_REQUIREMENT'      // Government notification/syllabus explicitly requires it
  | 'PREPARATION_TOPIC'        // Topic derived from official syllabus
  | 'RECOMMENDED_PREPARATION'  // GovOS recommendation for preparation
  | 'OPTIONAL_RESOURCE';       // Helpful but not required

export interface StudyModuleRequirement {
  id: string;
  title: string;
  subject: SyllabusSubject;
  stage: 'TIER_1' | 'TIER_2' | 'BOTH';
  requirementType: RequirementProvenanceType;
  officialClause: string;
  questionsCount: number;
  marks: number;
  negativeMarking: string;
  highYieldTopics: string[];
  keyTakeaways: string;
  provenance: DataProvenance;
}

export interface ExcludedModule {
  moduleId: string;
  moduleName: string;
  reason: string;
  applicableOnlyTo: string;
}

export interface PostStudyPath {
  postId: string;
  postName: string;
  department: string;
  classification: string;
  payLevel: string;
  tier1: {
    commonModules: StudyModuleRequirement[];
    additionalModules: StudyModuleRequirement[];
    excludedModules: ExcludedModule[];
  };
  tier2: {
    paper1Mandatory: boolean;
    paper2StatisticsRequired: boolean;
    computerQualifyingThreshold: 'STANDARD_18_MARKS_QUALIFYING' | 'HIGHER_CUTOFF_MANDATED_CPT';
    destTypingThreshold: 'STANDARD_QUALIFYING' | 'HIGHER_ACCURACY_MANDATED';
    commonModules: StudyModuleRequirement[];
    additionalModules: StudyModuleRequirement[];
    excludedModules: ExcludedModule[];
  };
  physicalMedical?: {
    required: boolean;
    maleHeightChest?: string;
    femaleHeightWeight?: string;
    physicalTest?: string;
    colorBlindnessAllowed: boolean;
  };
}

/**
 * A mock application form, authored from one exam's own notice.
 *
 * The simulator component holds no form content of its own: every module, field, option
 * and trap below is read from the authority's document and names the page it came from,
 * so the practice form cannot drift from the real one and cannot inherit another exam's
 * shape. `examId` is checked before anything renders — a spec is served to exactly one exam.
 */
export interface ApplicationSimulatorField {
  id: string;
  label: string;
  kind: 'TEXT' | 'DATE' | 'SELECT' | 'RADIO';
  /** Prefilled so the candidate edits a realistic form rather than typing one from blank. */
  defaultValue: string;
  options?: { value: string; label: string }[];
  /** What the notice itself says about this field, shown under the input. */
  noteFromNotice?: string;
}

export interface ApplicationSimulatorModule {
  moduleNumber: number;
  /** The portal's own name for this card/module, not a name GovOS invented. */
  cardName: string;
  title: string;
  introduction: string;
  /** Where in the source document this module is described. */
  noticeReference: string;
  fields: ApplicationSimulatorField[];
}

/**
 * When a mistake fires. Every rule is a fact the notice states, never a guess:
 * - VALUE_IN      the candidate picked an option the notice rules out
 * - VALUE_IN_ALL  a combination the notice rules out (e.g. claiming a fee exemption
 *                 that the candidate's own category does not carry)
 * - DATE_OUTSIDE  a date outside the window the notice prints
 */
export type ApplicationSimulatorRule =
  | { kind: 'VALUE_IN'; fieldId: string; values: string[] }
  | { kind: 'VALUE_IN_ALL'; conditions: { fieldId: string; values: string[] }[] }
  | { kind: 'DATE_OUTSIDE'; fieldId: string; earliest: string; latest: string };

export interface ApplicationSimulatorTrap {
  id: string;
  rule: ApplicationSimulatorRule;
  severity: 'CRITICAL' | 'WARNING';
  title: string;
  problem: string;
  whyItMatters: string;
  rememberRule: string;
  /** The notice's own wording, and where it sits. */
  officialClause: string;
  noticeReference: string;
}

export interface ApplicationSimulatorSpec {
  /** The one exam this form belongs to. Checked before render; never defaulted. */
  examId: string;
  portalName: string;
  portalUrl: string;
  sourceDocumentTitle: string;
  sourceDocumentUrl: string;
  /** One line naming what the mock form is modelled on, shown above it. */
  modelledOnNote: string;
  modules: ApplicationSimulatorModule[];
  traps: ApplicationSimulatorTrap[];
  /** Shown when a submission trips no trap at all. */
  cleanSubmissionNote: string;
  provenance: DataProvenance;
}

export interface ApplicationGuideData {
  officialPortal: string;
  /** Present only where the exam's own form has been authored from its own notice. */
  simulator?: ApplicationSimulatorSpec;
  otrSteps: OTRStep[];
  photoRules: DocumentSpecification;
  signatureRules: DocumentSpecification;
  certificateRules: CertificateValidityRule[];
  rejectionPitfalls: {
    pitfall: string;
    consequence: string;
    prevention: string;
  }[];
  /** The documents the notice lists, by name, each cited. Not certificate-validity rules. */
  requiredDocuments?: ApplicationRequiredDocument[];
  /** The fee as the notice printed it, with the exemptions it stated. */
  fee?: ApplicationFeeDetails;
}

export interface ApplicationRequiredDocument {
  id: string;
  name: string;
  required: boolean;
  specifications: string[];
  provenance?: DataProvenance;
}

export interface ApplicationFeeDetails {
  /** Amounts exactly as printed (strings, so no rounding or currency is assumed). */
  amounts: string[];
  /** A rule with `feeType` is one named fee the notice printed (application processing,
   * examination, total), with its own sentence in `statedAs`. */
  rules: { scope: string; amount: string; isExempt: boolean; feeType?: string; statedAs?: string }[];
  acceptedModes: string[];
  /** `exemptedFeeType`: which fee the exemption lifts, where the notice names it. */
  exemptions: { category: string; statedAs: string; exemptedFeeType?: string; provenance?: DataProvenance }[];
  statedAs?: string;
  provenance?: DataProvenance;
}

export interface RoadmapPhase {
  phaseNumber: number;
  phaseTitle: string;
  durationWeeks: number;
  focusArea: string;
  weeklySchedule: {
    weekNumber: number;
    weekTitle: string;
    goals: string[];
    suggestedDailyHours: number;
    milestoneTest: string;
  }[];
}

export interface RoadmapTrack {
  id: 'TRACK_90_DAYS' | 'TRACK_180_DAYS' | 'TRACK_WORKING_PRO';
  name: string;
  subtitle: string;
  targetDailyHours: number;
  suitableFor: string;
  phases: RoadmapPhase[];
  dailyTimetable: {
    timeSlot: string;
    activity: string;
    focus: string;
  }[];
}

/**
 * One admit-card event, exactly as one authority published it.
 *
 * `AdmitCardDetails` below holds one admit card per exam, with one date, one URL and a
 * boolean for whether a city slip exists. Four real authorities publish nothing that fits
 * that shape: one issues a city intimation and an admit card on two different dates from
 * one notice; one issues a call letter per stage at month precision; one publishes a rule
 * ("7 days before examination") and no date at all. So an exam holds a *list* of events.
 *
 * Every field here is something an authority actually printed:
 *
 * - `kind` keeps the two documents apart. A city intimation tells a candidate which city;
 *   an admit card admits them to the hall. Merging them is the defect this type replaces.
 * - `officialLabel` is the authority's own word — "e-Admit Card", "Call Letter",
 *   "Admission Certificate" — because that is what a candidate will look for on its site.
 * - `releasedAt` and `examDate` are separate, always. They sit in the same sentence of a
 *   real notice, and confusing them sends someone to a centre on the wrong day.
 * - `releaseRule` holds a relative rule where the authority published one instead of a
 *   date. GovOS does not resolve it into a date, because the exam date it counts back from
 *   can itself move.
 * - `releasePrecision` says whether a day or only a month was printed, so "August, 2026" is
 *   never rendered as 1 August.
 * - `downloadUrl` appears only where the authority published a direct link, which is almost
 *   nowhere. `portalUrl` is where a candidate signs in, and is a different claim.
 */
export interface ExamAdmitCardEvent {
  id: string;
  examId: string;
  kind: 'ADMIT_CARD' | 'CITY_INTIMATION' | 'EXAM_INTIMATION' | 'OTHER';
  officialLabel: string;
  /** The whole row or headline it was read from, where longer than the document's name. */
  sourceLabel?: string;
  status: 'VERIFIED' | 'NEEDS_REVIEW' | 'NOT_PUBLISHED' | 'NOT_EXTRACTED';
  /** The cycle the source names — never the record's own, so a past cycle stays past. */
  cycle?: string;
  /** The stage this admits to, in the authority's own word ("Tier-I", "Preliminary"). */
  stageLabel?: string;
  stageRef?: string;
  releasedAt?: string;
  releasePrecision?: 'DAY' | 'MONTH';
  releaseNote?: string;
  releaseRule?: string;
  releaseRuleNote?: string;
  availableUntil?: string;
  /** The examination's own date, where the same source stated it. Never a release date. */
  examDate?: string;
  examDateNote?: string;
  portalUrl?: string;
  portalNote?: string;
  /** Only where the authority published a file link of its own. Never its homepage. */
  downloadUrl?: string;
  credentials?: string[];
  documents?: string[];
  instructions?: string[];
  supersedes?: string;
  note?: string;
  provenance?: DataProvenance;
}

export interface AdmitCardDetails {
  status: 'AVAILABLE' | 'NOT_YET_ANNOUNCED' | 'EXPIRED';
  releaseDateStr: string;
  officialPortalUrl: string;
  loginCredentialsRequired: string[];
  instructions: string[];
  cityIntimationAvailable: boolean;
  cityIntimationUrl?: string;
  regionPortals?: {
    regionName: string;
    regionCode: string;
    statesCovered: string;
    portalUrl: string;
    status: 'ACTIVE' | 'SOON';
  }[];
}

export interface ExamDayChecklistItem {
  id: string;
  category: 'DOCUMENTS' | 'TIMING' | 'ITEMS_ALLOWED' | 'ITEMS_PROHIBITED' | 'CENTRE_INSTRUCTIONS';
  title: string;
  description: string;
  isMandatory: boolean;
  // Optional source for this instruction. An item is treated as officially verified only
  // when it carries a provenance whose verificationLevel is OFFICIALLY_VERIFIED; without
  // one it is authored-but-unverified and must never be shown under an official badge.
  provenance?: DataProvenance;
}

export interface ResultActionOption {
  title: string;
  description: string;
  badge?: string;
  linkSection?: number;
  recommendedTimeline?: string;
}

/**
 * One result an authority declared (or scheduled), read from its own document.
 *
 * `MultiTierResultEntry` above is the *candidate's own* self-assessment — the marks they
 * type in. This is different: it is the authority's own act of declaring a result, with a
 * date, a document and provenance. An exam holds a list of these, because a cycle has many
 * (a Prelims written result, a Mains result, a final merit list), and the shape assumes no
 * fixed Prelims → Mains → Final progression — the stage is whatever the authority named.
 *
 * Every field is something the authority published:
 * - `kind` keeps the types apart (a written result, a final result, a shortlist, a merit
 *   list, a scorecard) and, crucially, marks a `SCHEDULED` row — a date a result is expected
 *   — so it can never render as a declaration.
 * - `declaredAt` is only ever a real declaration; `expectedAt` is only ever a scheduled row.
 * - `qualification` is carried only where the source states it, so a shortlist never reads
 *   as a selection.
 * - `documentUrl` appears only where the authority published a file link on its own host;
 *   `portalUrl` is where a candidate signs in, and is a different claim.
 * - `lifecycle` / `supersedes` carry a revised or cancelled result's relationship to the
 *   one it replaced, rather than overwriting it.
 *
 * Candidate-level data (roll numbers, names, ranks, marks) is deliberately absent: where an
 * authority publishes a list, GovOS links to it and transcribes no individual.
 */
export interface ExamResultDeclaration {
  id: string;
  examId: string;
  kind:
    | 'RESULT' | 'WRITTEN_RESULT' | 'STAGE_RESULT' | 'FINAL_RESULT' | 'SHORTLIST'
    | 'QUALIFIED_LIST' | 'MERIT_LIST' | 'SCORECARD' | 'MARKS' | 'SELECTION' | 'WAITLIST'
    | 'DV_SHORTLIST' | 'INTERVIEW_SHORTLIST' | 'RECOMMENDATION' | 'SCHEDULED' | 'OTHER';
  label: string;
  sourceLabel?: string;
  isDeclaration: boolean;
  status: 'VERIFIED' | 'NEEDS_REVIEW' | 'NOT_PUBLISHED' | 'NOT_EXTRACTED';
  lifecycle: 'ORIGINAL' | 'REVISED' | 'CANCELLED' | 'SUPERSEDED';
  cycle?: string;
  stageLabel?: string;
  stageRef?: string;
  postLabel?: string;
  declaredAt?: string;
  declaredPrecision?: 'DAY' | 'MONTH';
  declaredNote?: string;
  expectedAt?: string;
  expectedPrecision?: 'DAY' | 'MONTH';
  expectedNote?: string;
  qualification?: 'QUALIFIED' | 'NOT_QUALIFIED' | 'SHORTLISTED' | 'SELECTED' | 'RECOMMENDED' | 'WAITLISTED';
  qualifiedCount?: number;
  nextStep?: string;
  nextStageRef?: string;
  documentUrl?: string;
  portalUrl?: string;
  cutoffs?: { marks?: number; basis?: string; scope?: string }[];
  supersedes?: string;
  note?: string;
  provenance?: DataProvenance;
}

export interface ResultNextStepStage {
  status: 'QUALIFIED' | 'NOT_QUALIFIED' | 'AWAITING_RESULT' | 'SKILL_TEST' | 'DOCUMENT_VERIFICATION';
  headline: string;
  summary: string;
  actions: ResultActionOption[];
  /** True for GovOS guidance derived from official facts — never an official statement. */
  isGuidance?: boolean;
  /** What the guidance was derived from, in words. */
  basis?: string;
  fromStage?: string;
  nextStage?: string;
  provenance?: DataProvenance;
  contingencyPlan?: {
    summary: string;
    alternativeExams: string[];
    weakAreaStrategy: string;
  };
}

/** Minimum qualification a candidate needs before this exam is worth showing them. */
export type ExamQualificationLevel = 'CLASS_10' | 'CLASS_12' | 'GRADUATION' | 'POST_GRADUATION';

/** Career field buckets used by the Exam Finder discovery filters. */
export type ExamCareerField =
  | 'Government Job'
  | 'Civil Services & Governance'
  | 'Banking & Financial Sector'
  | 'Indian Railways'
  | 'Defence & Armed Forces'
  | 'State Public Services'
  | 'Teaching & Education'
  | 'Engineering & Technology';

export type ExamCategoryTag =
  | 'CIVIL_SERVICES'
  | 'STATE_PSC'
  | 'STAFF_SELECTION'
  | 'BANKING'
  | 'RAILWAYS'
  | 'DEFENCE';

export interface VacancyBreakupTable {
  id: string;
  documentTitle: string;
  documentUrl: string;
  pages: number[];
  /** The arithmetic the table reconciled against its own printed totals. */
  checks: string[];
  /** Each counting column's header path, as printed ("OC / MZ1 / UR"). */
  columns: string[];
  rows: {
    postId: string;
    postCode: string;
    printedName: string;
    zone: string;
    counts: { fresh: number; carriedForward: number }[];
    postTotal?: number;
    page?: number;
  }[];
  tableTotal?: number;
  provenance: DataProvenance;
}

export interface Exam {
  id: string;
  code: string;
  title: string;
  authorityName: string;
  officialDomain: string;
  crucialEligibilityDate: string;
  /** Minimum qualification level accepted. Used by the Exam Finder persona filter. */
  minimumQualification?: ExamQualificationLevel;
  /** Career fields this exam leads to. Used by the Exam Finder interest filter. */
  careerFields?: ExamCareerField[];
  /** Major exam cluster category used for behavioral recommendation and transfer learning */
  categoryTag?: ExamCategoryTag;
  isGoldenJourney: boolean;
  isDemoData: boolean;
  overviewDescription: string;
  /**
   * What passing the exam gives a candidate. RECRUITMENT (the default when absent): it fills posts, so posts,
   * vacancies, pay and post-wise age bands apply. ELIGIBILITY_TEST: a qualifying test (a TET, say) that fills no
   * post; it has no vacancies, pay or post-wise age band, and nothing may describe those as "not announced yet".
   * ADMISSION_TEST: an entrance test whose scores decide admission to institutions (JEE (Main), say); it fills no
   * post either, and its merit is the authority's own score, not a recruitment's posts.
   */
  examNature?: 'RECRUITMENT' | 'ELIGIBILITY_TEST' | 'ADMISSION_TEST';
  vacanciesTotal?: string;
  /** Evidence for this record's scalar facts (vacanciesTotal, crucialEligibilityDate), keyed by
   *  field name. A fact with no entry has no cited source and shows no Evidence action. */
  factEvidence?: Partial<Record<'vacanciesTotal' | 'crucialEligibilityDate', DataProvenance>>;
  posts: PostRequirement[];
  dates: ImportantDate[];
  globalRuleGroup: RuleGroup;
  stages: ExamStage[];
  /**
   * The exam's structure as its authority published it, read by the exam builder and
   * merged into this record. Absent where no official pattern has been read yet, and the
   * section falls back to `stages`.
   */
  patternTree?: ExamPatternNode[];
  syllabus: SyllabusTopic[];
  /**
   * GOVOS_GUIDANCE for a machine-acquired exam: a suggested order over its verified syllabus
   * topics, built deterministically by the exam builder. It carries no durations and no topic
   * that is not in the syllabus, and it is never an official statement.
   */
  studyGuidance?: {
    source: string;
    generatedBy: string;
    disclaimer: string;
    basis?: string;
    steps: { topicId: string; topicName: string; subject: string; rationale: string }[];
  };
  /**
   * Vacancy break-ups the authority printed as ruled tables, read from the drawn grid by the
   * exam builder. A table is present only when its own printed totals reconciled and every
   * row joined one post; its columns are the table's own header paths, as printed.
   */
  vacancyBreakups?: VacancyBreakupTable[];
  /**
   * The syllabus as its authority published it, read by the exam builder from that
   * authority's own documents. Absent where no official syllabus has been read — which for
   * some exams is because the authority publishes none, and the section says which.
   */
  syllabusTree?: ExamSyllabusNode[];
  /**
   * The question papers this exam's own authority publishes, each with the exact identity
   * its own naming gives it. Absent where the authority publishes none.
   */
  officialPapers?: ExamOfficialPaper[];
  /**
   * The answer keys this exam's own authority has issued, each bound to an exact paper.
   * Absent where the authority issues none.
   */
  answerKeys?: ExamAnswerKey[];
  practiceQuestions: PracticeQuestion[];
  corrigendums: CorrigendumNotice[];
  cutoffsHistory: CutoffEntry[];
  resources: ResourceItem[];
  faqs: FAQItem[];
  applicationGuide: ApplicationGuideData;
  roadmapTracks: RoadmapTrack[];
  admitCardDetails?: AdmitCardDetails;
  /**
   * The admit-card events this exam's authority actually published, read from its own
   * documents. Present only where they were read; absent means GovOS has not read them,
   * which the section says in words rather than rendering as "not yet announced".
   */
  admitCardEvents?: ExamAdmitCardEvent[];
  examDayChecklist?: ExamDayChecklistItem[];
  resultNextSteps?: ResultNextStepStage[];
  /**
   * The result declarations this exam's authority actually published, read from its own
   * documents. Present only where they were read; absent means GovOS has not read them,
   * which the section says in words rather than rendering as "not declared".
   */
  resultDeclarations?: ExamResultDeclaration[];
  /** The eligibility cards shown in section 03 — each exam states its own rules, cited. */
  eligibilityHighlights?: { title: string; body: string; provenance: DataProvenance }[];
  /** The portals listed in section 12 — the authority's own, plus the ones its notice sends candidates to. */
  officialLinks?: { title: string; url: string; note: string; provenance?: DataProvenance }[];
  /** One line naming the document and section the syllabus was read from. */
  syllabusSourceNote?: string;
  /**
   * Age relaxations this authority published, each cited. Absent where the exam's notice
   * has not been read for them — which is not the same as the authority granting none, and
   * the UI must not present it as such.
   */
  ageRelaxations?: AgeRelaxationEntry[];
  /**
   * 'MACHINE_ACQUIRED' when this exam was materialized at runtime by the universal engine
   * (Phase 3) and served from the runtime registry; absent/'AUTHORED' for records in data.ts.
   * Both origins satisfy the same Exam contract.
   */
  origin?: 'AUTHORED' | 'MACHINE_ACQUIRED';
  /**
   * Per-section completeness carried from the engine for a machine-acquired exam, keyed by the
   * section id (e.g. 'syllabus'). `state` is engine metadata so the UI can tell an honest
   * absence from an unpublished one; it is never rendered as raw enum text.
   */
  sectionStates?: Record<string, {
    state: string; nature: string; studentStatusSummary: string; sectionNum: number; isApplicable: boolean;
    /** The source roles whose documents are, by themselves, evidence for this section. Where the record
     *  states them they govern; otherwise the platform's default for the section id applies
     *  (SECTION_EVIDENCE_ROLES, ui.tsx). A new section needs this, not a code change. */
    evidenceRoles?: ResourceRole[];
  }>;
  /**
   * The materializer's ledger for a machine-acquired exam: what it held back from display and
   * why (e.g. a document list read where posts were expected). Audit data; never a fact.
   */
  materialization?: {
    version?: string;
    postsWithoutPrintedGroup?: string[];
    heldForReview?: Record<string, { reason: string; partial?: boolean; items?: unknown[] }>;
  };
}

export interface UserProfile {
  dateOfBirth: string;
  degree: string;
  branch: string;
  mathsIn12thWith60Percent?: boolean;
  statisticsInDegree?: boolean;
  percentage: number;
  category: 'GENERAL' | 'OBC' | 'SC' | 'ST' | 'PwBD' | 'EWS';
  /** Not asked by any GovOS form, so absent unless one does; a default here was a value the candidate never gave. */
  gender?: 'Male' | 'Female' | 'Other';
  domicileState: string;
  nationality: string;
  physicalFitnessDeclared?: boolean;
  colorBlind?: boolean;
}

export interface PostVerdict {
  postId: string;
  postName: string;
  department: string;
  payLevel: string;
  eligible: boolean;
  /** UNKNOWN: the record carries no age limit for this post, or no date to reckon age on. */
  ageStatus: 'OK' | 'EXCEEDED' | 'UNDERAGE' | 'UNKNOWN';
  calculatedAge: number;
  maxPermissibleAge: number;
  /** UNKNOWN: the record states no qualification for this post, states one GovOS cannot check from a
   *  profile, or the candidate's own qualification could not be read. Never read as a pass or a fail. */
  qualStatus: 'OK' | 'DISQUALIFIED' | 'UNKNOWN';
  physicalStatus: 'OK' | 'RESTRICTED';
  reason: string;
  officialClause: string;
}

export interface EligibilityDiagnostic {
  isEligible: boolean;
  /**
   * NOT_EVALUABLE: the record lacks what a verdict needs (no posts, no published age limit,
   * or no crucial date). Never shown as eligible or ineligible.
   */
  status: 'ELIGIBLE' | 'CONDITIONAL' | 'INELIGIBLE' | 'NOT_EVALUABLE';
  calculatedAgeOnCutoff: {
    years: number;
    months: number;
    days: number;
    crucialDate: string;
  };
  categoryRelaxationApplied: string;
  totalEligiblePosts: number;
  totalAvailablePosts: number;
  legalClauses: string[];
  plainEnglishExplanation: string;
  postVerdicts: PostVerdict[];
}

/** Trust-pipeline monitoring record for one official source endpoint (Admin Trust Panel). */
export interface SourceHealthLog {
  id: string;
  endpointUrl: string;
  authorityCode: string;
  httpStatus: number;
  checkedAt: string;
  rawContentHash: string;
  normalizedContentHash: string;
  textChanged: boolean;
  adminReviewStatus: 'HEALTHY' | 'CONFLICT_DETECTED' | 'REVIEWED' | 'FAILED';
  previousValue?: string;
  newValue?: string;
}

// --- Notification & Timeline Types ---

export type NotificationChannel = 'IN_APP' | 'PUSH' | 'EMAIL' | 'WHATSAPP';

export type NotificationEventType = 
  | 'APPLICATION_OPEN' 
  | 'APPLICATION_DEADLINE' 
  | 'CORRECTION_WINDOW' 
  | 'ADMIT_CARD' 
  | 'EXAM_DATE' 
  | 'ANSWER_KEY' 
  | 'RESULT';

export interface NotificationPreference {
  channels: {
    inApp: boolean; // default: true
    browserPush: boolean; // default: false
    email: boolean; // default: false
    whatsapp: boolean; // default: false
  };
  contactInfo: {
    email: string;
    phone: string;
    whatsappVerified: boolean;
  };
  eventSubscriptions: {
    applicationOpening: boolean;
    applicationDeadlines: boolean;
    correctionWindows: boolean;
    admitCards: boolean;
    examDates: boolean;
    results: boolean;
  };
  reminderSchedule: {
    sevenDaysBefore: boolean;
    threeDaysBefore: boolean;
    oneDayBefore: boolean;
    lastDayHoursBefore: boolean;
  };
}

export interface CandidateNotification {
  id: string; // Unique deterministic key e.g. "notif-ssc-cgl-2026-APPLICATION_DEADLINE-3D"
  examId: string;
  examCode: string;
  examTitle: string;
  eventType: NotificationEventType;
  title: string;
  message: string;
  channelsDelivered: NotificationChannel[];
  actionType: 'EXAM_DETAIL' | 'APPLICATION_GUIDE' | 'CALENDAR' | 'TIMELINE' | 'ADMIT_CARD' | 'RESULT';
  actionPayload?: any;
  priority: 'CRITICAL' | 'HIGH' | 'NORMAL';
  createdAt: string;
  scheduledDateStr?: string;
  isRead: boolean;
}

// --- Live resources (server-refreshed, cached in SQLite) --------------------------------

/**
 * An authority's live board that GovOS's server reads for one exam (`LIVE_NOTICE_BOARDS` in data.ts).
 * `board` names the server's reader, `scope` its filter for this exam, `scopeLabel` the exam's name in that
 * filter's terms. An exam with no entry has no live board: nothing is inferred from its id.
 */
export interface LiveNoticeBoard {
  board: 'SSC_NOTICE_BOARD' | 'UPSC_EXAMINATION_PAGES';
  scope: 'cgl' | 'cse';
  scopeLabel: string;
}

/** One attachment on an SSC notice-board entry, as an absolute link on ssc.gov.in. */
export interface SscNoticeFile {
  name: string;
  url: string;
  sizeKb: number;
}

/** An entry from SSC's own notice board, read from the portal's public API. */
export interface SscNotice {
  id: string;
  headline: string;
  /** YYYY-MM-DD */
  createdAt: string;
  files: SscNoticeFile[];
  isCgl: boolean;
  /** True when `createdAt` is the day GovOS first saw the item, because the authority printed no date. */
  dateIsFirstSeen?: boolean;
}

export interface SscNoticeFeed {
  items: SscNotice[];
  total: number;
  scope: 'cgl' | 'all';
  fetchedAt: string | null;
  stale: boolean;
  error: string | null;
  source: string;
  intervalHours: number;
}

/** A recent upload from a YouTube channel's public Atom feed. */
export interface ChannelUpload {
  videoId: string;
  title: string;
  /** YYYY-MM-DD */
  published: string;
  url: string;
}

export interface ChannelUploadFeed {
  items: ChannelUpload[];
  fetchedAt: string | null;
  error?: string;
}

/** A resource the verifier added at runtime from the Trust Panel — no code edit involved. */
export interface ResourceAddition {
  id: string;
  title: string;
  url: string;
  subject: string;
  resourceFormat: ResourceItem['resourceFormat'];
  author: string;
  description: string;
  addedAt: string;
  addedFrom: string;
  findingId?: number | null;
  /** The one exam whose library shows this addition. */
  examId?: string | null;
  /** OFFICIAL: on the exam's own authority's estate. GOVERNMENT_SITE: another government host -- not this
   *  authority's statement. Decided by the server from the URL and the exam, never by a client. */
  sourceKind?: 'OFFICIAL' | 'GOVERNMENT_SITE' | 'TRUSTED_PUBLIC' | 'THIRD_PARTY';
}

/** The fields a verifier may set when adding or amending a syllabus topic. */
export interface SyllabusRevisionTopic {
  subject?: SyllabusTopic['subject'];
  tier?: SyllabusTopic['tier'];
  topicName?: string;
  subtopics?: string[];
  weightagePercentage?: number | null;
  avgQuestions?: number | null;
  isHighYield?: boolean | null;
}

/**
 * One verifier decision about the syllabus, stored on the server and merged over the
 * register's seed at runtime. ADD brings a topic in, AMEND changes fields of an existing
 * one, RETIRE hides one. Each cites the notice it was read from.
 */
export interface SyllabusRevision {
  id: string;
  examId: string;
  kind: 'ADD' | 'AMEND' | 'RETIRE';
  topicId?: string | null;
  topic?: SyllabusRevisionTopic | null;
  note?: string | null;
  noticeTitle?: string | null;
  noticeUrl?: string | null;
  noticeDate?: string | null;
  appliedAt: string;
  appliedBy: string;
}

/** Notices on the live board that may change a syllabus, dated after it was verified. */
export interface SyllabusWatch {
  items: SscNotice[];
  fetchedAt: string | null;
  stale: boolean;
  error: string | null;
  /** null when no live board is wired for the exam. */
  source: string | null;
  note?: string;
}

export interface ResourceHealthSync {
  results: ResourceLinkCheck[];
  pending: number;
  lastRun: string | null;
  intervalHours: number;
}

export interface LiveResourceStatus {
  sscFetchedAt: string | null;
  healthLastRun: string | null;
  healthTracked: number;
  healthPending: number;
  feedIntervalHours: number;
  healthIntervalHours: number;
}

// ============================================================================
// Time-Aware Behaviour-Based Recommendations
// (Inspired by Time-Decayed Bayesian Personalized Ranking Principles)
// ============================================================================

export type UserInteractionType =
  | 'SEARCH'
  | 'VIEW'
  | 'BOOKMARK'
  | 'FOLLOW'
  | 'RESOURCE_ACCESS'
  | 'SYLLABUS_READ';

export interface UserInteractionEvent {
  id: string;
  type: UserInteractionType;
  targetId?: string;
  targetType?: 'EXAM' | 'RESOURCE' | 'TOPIC' | 'SEARCH_QUERY';
  examId?: string;
  categoryTag?: ExamCategoryTag;
  timestamp: number;
  metadata?: Record<string, any>;
}

export interface ExamRecommendation {
  exam: Exam;
  /**
   * Normalized recommendation relevance score (0 - 100).
   * Represents relative relevance derived from candidate behavioral signals, time decay,
   * exam cluster affinity, and educational profile information.
   * NOT a probability of selection or an eligibility guarantee.
   */
  score: number;
  reasons: string[];
  matchStrength: 'STRONG' | 'MODERATE' | 'EXPLORATORY';
  primarySignal: string;
  /** Whether anything the candidate did in GovOS points at this exam. Without it the score is only the profile
   *  prior, and the page must not call it an "activity match". */
  fromActivity: boolean;
}

// --- Conversation context, shared by every chat in the platform ---------------------------

/** Which chat a turn belongs to. History is kept per channel, context is shared. */
export type ChatChannel = 'ASSISTANT' | 'PRACTICE' | 'RESOURCES';

/** Where the candidate stands in this exam's cycle, derived from the exam's own dates. */
export type CandidateStage =
  | 'BEFORE_NOTIFICATION'
  | 'APPLICATION_OPEN'
  | 'APPLICATION_CLOSED'
  | 'PRE_EXAM'
  | 'POST_EXAM';

/**
 * One turn of a conversation. The assistant records what it took the turn to be about, so
 * the next message ("when is it?", "make it harder") can inherit that subject instead of
 * being read as a fresh, contextless question.
 */
export interface ConversationTurn {
  role: 'user' | 'assistant';
  text: string;
  /** Intent the assistant settled on: 'dates', 'eligibility', 'practice', 'resource'… */
  intent?: string;
  /** Plain-language subject of the turn, used to expand a later follow-up. */
  subject?: string;
  examId?: string;
  /** Practice chat only: what was built, so "20 of those, harder" works. */
  topics?: string[];
  count?: number;
  difficulty?: string;
  at: string;
}

/**
 * Everything a chat should weigh before answering, in the platform's priority order:
 * the message, then recent turns, then the active exam/post, then the candidate's own
 * profile and progress, then the verified register.
 */
export interface ChatContext {
  channel: ChatChannel;
  exam: Exam;
  targetPost?: PostRequirement;
  profile?: UserProfile | null;
  stage: CandidateStage;
  /** Days until the application closes; negative once it has closed. Null when unknown. */
  daysToApplicationClose?: number | null;
  history: ConversationTurn[];
}

/**
 * Universal Canonical Exam Fact Overlay (Phase 1).
 * Additive, provenance-carrying, revision-aware machine fact.
 */
export type ExamFactOverlayKind = 'ADD' | 'AMEND' | 'SUPERSEDE' | 'RETIRE' | 'CONFLICT';

export interface ExamOverlayScope {
  stageId?: string;
  paperId?: string;
  postId?: string;
  ruleId?: string;
  categoryLabel?: string;
  subject?: string;
  topicId?: string;
  levelLabel?: string;
}

export interface ExamFactOverlay {
  id: string;
  examId: string;
  cycle: string; // Strict year/cycle isolation (e.g. '2026')
  domain: string; // e.g. 'dates', 'posts', 'eligibility', 'pattern', 'syllabus', etc.
  targetId?: string;
  targetScope?: ExamOverlayScope;
  kind: ExamFactOverlayKind;
  value: any;
  provenance: DataProvenance;
  status: 'VERIFIED' | 'NEEDS_REVIEW' | 'NOT_PUBLISHED';
  supersedesId?: string;
  previousValue?: any;
  effectiveDate?: string;
  conflictNote?: string;
  createdAt: string;
  createdBy: string;
  retired: boolean;
}


// ==========================================================================
// Naive-student discovery — the typed result of `discoverExams(profile, exams)`
// ==========================================================================
//
// A student who knows only "I want to write a government exam" asks two things: which exams
// can I consider given what is actually true about me, and why is each one shown. The answer
// is a projection of the EXISTING eligibility engine (`evaluatePostEligibility`) over the whole
// exam universe. Nothing here is a second rule system: every verdict below is that engine's
// verdict, and every reason names the exam's own verified data.

/**
 * The profile fields discovery accepts — only those an existing eligibility rule consumes.
 * Each is optional because a naive student may not know it yet: a missing field that a rule
 * needs is reported as INSUFFICIENT_INFORMATION, never guessed.
 *
 *   dateOfBirth               age as on the exam's crucial date vs. each post's minAge/maxAge
 *   category                  the exam's own published age relaxation for that category
 *   degree                    the engine's bachelor's-degree check (final-year is accepted)
 *   branch / statisticsInDegree / mathsIn12thWith60Percent
 *                             a post's special qualification, where the engine checks one
 *   physicalFitnessDeclared / colorBlind
 *                             posts with physical standards (`PostRequirement.physicalRequired`)
 */
export type DiscoveryProfileField =
  | 'dateOfBirth' | 'category' | 'degree'
  | 'branch' | 'statisticsInDegree' | 'mathsIn12thWith60Percent'
  | 'physicalFitnessDeclared' | 'colorBlind';

export interface DiscoveryProfile {
  dateOfBirth?: string;
  category?: UserProfile['category'];
  degree?: string;
  branch?: string;
  statisticsInDegree?: boolean;
  mathsIn12thWith60Percent?: boolean;
  physicalFitnessDeclared?: boolean;
  colorBlind?: boolean;
}

/**
 * Exam-level verdicts. The first three are the existing engine's own statuses. The last two are
 * honest states the engine cannot express on its own:
 *   INSUFFICIENT_INFORMATION  a rule the exam publishes needs a profile field the student has not
 *                             given; nothing was assumed in its place
 *   RULES_NOT_AVAILABLE       the exam's verified record carries no post-level eligibility rules
 *                             (the authority may not have published them, or they have not been
 *                             read yet) — never rendered as "you are not eligible"
 */
export type DiscoveryVerdict =
  | 'ELIGIBLE' | 'CONDITIONAL' | 'INELIGIBLE' | 'INSUFFICIENT_INFORMATION' | 'RULES_NOT_AVAILABLE';

export type DiscoveryPostVerdict = 'ELIGIBLE' | 'INELIGIBLE' | 'INSUFFICIENT_INFORMATION' | 'RULES_NOT_AVAILABLE';

export type DiscoveryRule = 'AGE' | 'QUALIFICATION' | 'PHYSICAL';

/** One rule's outcome for one post, in the exam's own terms, with the evidence it rests on. */
export interface DiscoveryReason {
  rule: DiscoveryRule;
  /** PASS/FAIL are the engine's outcome; UNKNOWN means a needed input or a needed rule is absent. */
  outcome: 'PASS' | 'FAIL' | 'UNKNOWN';
  /** The engine's own wording for this rule, or a statement of what is missing. Never invented. */
  text: string;
  /** Profile fields this rule needs and the student has not supplied. */
  missingFields: DiscoveryProfileField[];
  /** True when the exam's record has no verified rule of this kind for the post. */
  ruleNotPublished?: boolean;
  /** The verified data this outcome rests on (the post's clause, a published relaxation). */
  provenance: DataProvenance[];
}

export interface DiscoveryPostResult {
  postId: string;
  postName: string;
  department: string;
  verdict: DiscoveryPostVerdict;
  reasons: DiscoveryReason[];
  /** The post's own provenance, as authored or materialized. */
  provenance: DataProvenance;
  /** The existing engine's verdict this result was projected from; null where a needed input was absent. */
  engineVerdict: PostVerdict | null;
}

export interface DiscoveryExamResult {
  examId: string;
  examTitle: string;
  authorityName: string;
  /** The cycle actually evaluated (`getExamCycle`). No other cycle's rules are consulted. */
  cycle: string;
  origin: 'AUTHORED' | 'MACHINE_ACQUIRED';
  /** The date age is reckoned on, from the exam's own record; '' when the record has none. */
  crucialDate: string;
  verdict: DiscoveryVerdict;
  posts: DiscoveryPostResult[];
  /** Exam-level statements (why the verdict is what it is), each grounded in the record. */
  summary: string[];
  /** Union of the profile fields the exam's rules need and the student has not supplied. */
  missingFields: DiscoveryProfileField[];
  /** Every provenance the reasons cite, de-duplicated by id, so the UI can open "Sourced Clause". */
  provenanceRefs: DataProvenance[];
  counts: { eligible: number; ineligible: number; insufficient: number; rulesNotAvailable: number; total: number };
}

export interface DiscoveryResult {
  profile: DiscoveryProfile;
  /** In the universe's own order — discovery ranks nothing. */
  exams: DiscoveryExamResult[];
  universe: { authored: number; machineAcquired: number; total: number };
  /** Every field any exam asked for and the student has not given, so the UI can ask once. */
  missingFields: DiscoveryProfileField[];
}

