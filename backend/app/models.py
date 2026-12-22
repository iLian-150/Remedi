# 数据模型。列类型只用标准类型（Integer/String/Text/Float/Boolean/DateTime），
# JSON 以 TEXT 存序列化字符串 —— 与 docs/schema-design.md 一致，PostgreSQL 可直接迁移。
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_role_name", "role", "name"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(64), nullable=False, comment="姓名（登录用户名）")
    student_no = Column(String(32), unique=True, nullable=True, comment="学号，全局唯一；教师可为空")
    role = Column(String(16), nullable=False, comment="teacher | student")
    created_at = Column(DateTime, nullable=False, default=datetime.now)

    submissions = relationship("Submission", back_populates="student")
    essays = relationship("Essay", back_populates="student")


class TeacherTeachingFocus(Base):
    """教师显式标记的最近讲解；生成练习、浏览看板不代表已经讲过。"""
    __tablename__ = "teacher_teaching_focus"
    __table_args__ = (Index("ix_teacher_teaching_focus_latest", "teacher_id", "taught_at"),)

    teacher_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    subject = Column(String(32), primary_key=True)
    knowledge_point = Column(String(64), primary_key=True)
    taught_at = Column(DateTime, nullable=False, default=datetime.now)


class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(128), nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)

    questions = relationship("Question", back_populates="assignment")


class AssignmentTeacherComment(Base):
    """整份作业的教师评语；每位学生每份作业最多一条。"""
    __tablename__ = "assignment_teacher_comments"
    __table_args__ = (
        Index(
            "ix_assignment_teacher_comments_assignment_student",
            "assignment_id", "student_id", unique=True,
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
    published_at = Column(DateTime, nullable=False, default=datetime.now)


class Classroom(Base):
    """班级名册；同名学生由唯一学号区分，班级本身不承担邀请/注册流程。"""
    __tablename__ = "classrooms"
    __table_args__ = (Index("ix_classrooms_name", "name"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(64), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class TeacherSubject(Base):
    """教师可负责多门学科；登录态仍无密码，映射只用于数据和 Agent 范围。"""
    __tablename__ = "teacher_subjects"
    __table_args__ = (
        Index("ix_teacher_subjects_teacher_subject", "teacher_id", "subject", unique=True),
    )

    teacher_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    subject = Column(String(32), primary_key=True)


class ClassroomTeacherSubject(Base):
    """某位学科教师负责的班级；无需邀请链接，教师可按班级名称关联。"""
    __tablename__ = "classroom_teacher_subjects"

    classroom_id = Column(Integer, ForeignKey("classrooms.id"), primary_key=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    subject = Column(String(32), primary_key=True)


class ClassroomMember(Base):
    __tablename__ = "classroom_members"
    __table_args__ = (
        Index("ix_classroom_members_student_class", "student_id", "classroom_id", unique=True),
    )

    classroom_id = Column(Integer, ForeignKey("classrooms.id"), primary_key=True)
    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    joined_at = Column(DateTime, nullable=False, default=datetime.now)


class AssignmentClass(Base):
    """作业发布范围；没有关联行的历史作业按旧版全体可见规则兼容。"""
    __tablename__ = "assignment_classes"

    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    classroom_id = Column(Integer, ForeignKey("classrooms.id"), primary_key=True)


class SubjectKnowledgeChunk(Base):
    """按学科隔离的知识库文本片段，供对应学科 Agent 检索。"""
    __tablename__ = "subject_knowledge_chunks"
    __table_args__ = (
        Index("ix_subject_knowledge_chunks_subject_created", "subject", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    subject = Column(String(32), nullable=False)
    title = Column(String(160), nullable=False)
    content = Column(Text, nullable=False)
    source_name = Column(String(200), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class SubjectKnowledgePassage(Base):
    """关系库存原文与页码，Milvus 仅存可重建的子片段向量。"""
    __tablename__ = "subject_knowledge_passages"
    __table_args__ = (
        Index("ix_subject_knowledge_passages_document_chunk", "document_id", "chunk_index", unique=True),
        {"sqlite_autoincrement": True},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("subject_knowledge_chunks.id", ondelete="CASCADE"), nullable=False)
    parent_index = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    parent_content = Column(Text, nullable=False)
    page_number = Column(Integer, nullable=True)


class KnowledgeImportJob(Base):
    """持久化学科导入任务；原文件、逐页缓存与已提交文档一起支持断点恢复。"""
    __tablename__ = "knowledge_import_jobs"
    __table_args__ = (
        Index("ix_knowledge_import_jobs_subject_digest", "subject", "file_sha256", unique=True),
        Index("ix_knowledge_import_jobs_status_created", "status", "created_at"),
    )

    id = Column(String(32), primary_key=True)
    subject = Column(String(32), nullable=False)
    filename = Column(String(255), nullable=False)
    file_sha256 = Column(String(64), nullable=False)
    file_path = Column(Text, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(16), nullable=False, default="queued")
    stage = Column(String(24), nullable=False, default="queued")
    progress = Column(Integer, nullable=False, default=0)
    completed_pages = Column(Integer, nullable=False, default=0)
    total_pages = Column(Integer, nullable=False, default=0)
    message = Column(Text, nullable=False, default="等待导入")
    document_id = Column(Integer, ForeignKey("subject_knowledge_chunks.id"), nullable=True)
    vector_status = Column(String(16), nullable=False, default="pending")
    warnings_json = Column(Text, nullable=False, default="[]")
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class KnowledgeImportDismissal(Base):
    """关闭提示只影响当前教师，不删除原文件、任务或其他教师的任务提示。"""
    __tablename__ = "knowledge_import_dismissals"

    job_id = Column(String(32), ForeignKey("knowledge_import_jobs.id"), primary_key=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    dismissed_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentLearningMemory(Base):
    """由错题、订正和验证状态派生的结构化学生长期记忆。"""
    __tablename__ = "student_learning_memories"
    __table_args__ = (
        Index("ix_student_learning_memories_student_subject", "student_id", "subject"),
    )

    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    subject = Column(String(32), primary_key=True)
    knowledge_point = Column(String(64), primary_key=True)
    error_count = Column(Integer, nullable=False, default=0)
    corrected_count = Column(Integer, nullable=False, default=0)
    correction_success_rate = Column(Float, nullable=False, default=0.0)
    verification_pass_rate = Column(Float, nullable=False, default=0.0)
    state = Column(String(24), nullable=False, default="needs_practice",
                    comment="needs_practice | correcting | reinforcing | mastered")
    summary = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        Index(
            "ix_questions_assignment_order_id",
            "assignment_id",
            "order_num",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False)
    subject = Column(String(16), nullable=False, comment="学科代码，如 math、english、physics")
    knowledge_point = Column(String(64), nullable=False, comment="知识点")
    stem = Column(Text, nullable=False, comment="题干")
    standard_answer = Column(Text, nullable=True, comment="标准答案（不下发学生端）")
    order_num = Column(Integer, nullable=False, default=0)

    assignment = relationship("Assignment", back_populates="questions")


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False, index=True)
    status = Column(String(16), nullable=False, default="submitted", comment="submitted | graded")
    submitted_at = Column(DateTime, nullable=False, default=datetime.now)

    student = relationship("User", back_populates="submissions")
    question = relationship("Question")
    steps = relationship("Step", back_populates="submission", cascade="all, delete-orphan",
                         order_by="Step.seq")
    errors = relationship("Error", back_populates="submission", cascade="all, delete-orphan")


Index(
    "ix_submissions_student_question_latest",
    Submission.student_id,
    Submission.question_id,
    Submission.submitted_at.desc(),
    Submission.id.desc(),
)
Index(
    "ix_submissions_student_submitted_latest",
    Submission.student_id,
    Submission.submitted_at.desc(),
    Submission.id.desc(),
)
Index(
    "ix_submissions_status_submitted_latest",
    Submission.status,
    Submission.submitted_at.desc(),
    Submission.id.desc(),
)


class Step(Base):
    __tablename__ = "steps"
    __table_args__ = (
        Index(
            "ix_steps_submission_seq_id",
            "submission_id",
            "seq",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), nullable=False)
    seq = Column(Integer, nullable=False, comment="0=题干，1..n=学生作答步骤")
    text = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="pending",
                    comment="stem | ok | error | unparseable | skipped")

    submission = relationship("Submission", back_populates="steps")


class Error(Base):
    __tablename__ = "errors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), nullable=False, index=True)
    step_id = Column(Integer, ForeignKey("steps.id"), nullable=True)
    knowledge_point = Column(String(64), nullable=False, index=True, comment="冗余自题目，便于聚合")
    error_type = Column(String(16), nullable=False, comment="按学科归类的错因，长度不超过 16")
    confidence = Column(Float, nullable=False, comment="置信度 0~1")
    is_stubborn = Column(Boolean, nullable=False, default=False, comment="顽固误区")
    teacher_corrected = Column(Boolean, nullable=False, default=False)
    teacher_note = Column(Text, nullable=True)
    detail = Column(Text, nullable=True, comment="人类可读的诊断说明")
    created_at = Column(DateTime, nullable=False, default=datetime.now, index=True)

    submission = relationship("Submission", back_populates="errors")
    step = relationship("Step")


Index(
    "ix_errors_type_created_id",
    Error.error_type,
    Error.created_at.desc(),
    Error.id.desc(),
)


class Correction(Base):
    __tablename__ = "corrections"
    __table_args__ = (
        Index(
            "ix_corrections_student_error_submitted",
            "student_id", "error_id", "submitted_at", "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    error_id = Column(Integer, ForeignKey("errors.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False, comment="订正内容")
    is_correct = Column(Boolean, nullable=True, comment="true/false/NULL(无法判定)")
    note = Column(Text, nullable=True)
    submitted_at = Column(DateTime, nullable=False, default=datetime.now)


class QuestionRedo(Base):
    """Student's complete redo attempt for one submitted question."""
    __tablename__ = "question_redos"
    __table_args__ = (
        Index("ix_question_redos_student_submission_submitted", "student_id", "submission_id", "submitted_at", "id"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False, comment="整题重做的完整作答步骤")
    is_correct = Column(Boolean, nullable=True, comment="true/false/NULL(无法判定)")
    note = Column(Text, nullable=True)
    submitted_at = Column(DateTime, nullable=False, default=datetime.now)


class Essay(Base):
    __tablename__ = "essays"
    __table_args__ = (
        Index(
            "ix_essays_student_submitted_id",
            "student_id",
            "submitted_at",
            "id",
        ),
        Index(
            "ix_essays_student_question_submitted_id",
            "student_id",
            "question_id",
            "submitted_at",
            "id",
        ),
        Index(
            "ix_essays_status_submitted_id",
            "status",
            "submitted_at",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=True, index=True)
    text = Column(Text, nullable=False, comment="作文原文")
    scores_json = Column(Text, nullable=False, comment='JSON: {content,structure,grammar,vocabulary,expression,total}')
    grammar_issues_json = Column(Text, nullable=False, comment="JSON 数组: [{sentence_no,sentence,issue,suggestion}]")
    overall_comment = Column(Text, nullable=True)
    submitted_at = Column(DateTime, nullable=False, default=datetime.now)
    status = Column(String(16), nullable=False, default="submitted",
                    comment="submitted | deferred | superseded")

    student = relationship("User", back_populates="essays")


class ChatMessage(Base):
    """学生与主页 Agent 的对话记录（v0.3.0 新增表）。"""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(16), nullable=False, comment="user | assistant")
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class ChatSession(Base):
    """Agent 对话会话（v0.6.0 新增表）：一次「新对话」= 一条会话，
    旧会话保留在历史列表里可找回、可单独删除。标题默认「新对话」，
    第一条用户消息到达时自动改为该消息前 20 字。"""
    __tablename__ = "chat_sessions"
    __table_args__ = (
        Index(
            "ix_chat_sessions_user_updated_id",
            "user_id",
            "updated_at",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(128), nullable=False, default="新对话")
    message_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class ChatSessionMessage(Base):
    """会话内消息（v0.6.0 新增表）：与旧 chat_messages 分开存，
    上下文组装时只取当前会话的消息，会话之间互不串扰。"""
    __tablename__ = "chat_session_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(16), nullable=False, comment="user | assistant")
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)

    __table_args__ = (
        Index(
            "ix_chat_session_messages_session_created_id",
            "session_id",
            "created_at",
            "id",
        ),
    )


class ChatSessionMessageImage(Base):
    """聊天用户消息关联的服务器图片；文件本体保存在 UPLOAD_DIR。"""
    __tablename__ = "chat_session_message_images"

    message_id = Column(Integer, ForeignKey("chat_session_messages.id"), primary_key=True)
    file_path = Column(String(512), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)


class ChatSessionMessageMistakeLink(Base):
    """持久化助手回复关联的历史错题入口，便于重开会话后继续查看。"""
    __tablename__ = "chat_session_message_mistake_links"

    message_id = Column(Integer, ForeignKey("chat_session_messages.id"), primary_key=True)
    error_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class Notification(Base):
    """站内提醒（v0.3.0 新增表）：如教师一键纠错后提醒被纠错的学生。"""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False,
                     comment="接收提醒的用户")
    type = Column(String(32), nullable=False, comment="teacher_correction | ...")
    content = Column(Text, nullable=False, comment="提醒文案")
    related_submission_id = Column(
        Integer,
        ForeignKey("submissions.id"),
        nullable=True,
        index=True,
        comment="关联的提交（点提醒跳诊断报告用），可空",
    )
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


Index(
    "ix_notifications_user_created_id",
    Notification.user_id,
    Notification.created_at.desc(),
    Notification.id.desc(),
)
Index(
    "ix_notifications_user_is_read",
    Notification.user_id,
    Notification.is_read,
)


class Verification(Base):
    """二次验证记录（v0.4.0 新增表）：学生订正后做一道同知识点变式题，
    通过验证才算该知识点「已修复」。variant_json 存变式题全量
    （prompt / standard_steps / answer / mode），只把 prompt 下发给学生。"""
    __tablename__ = "verifications"
    __table_args__ = (
        Index(
            "ix_verifications_student_created_id",
            "student_id", "created_at", "id",
        ),
        Index(
            "ix_verifications_student_knowledge_status_latest",
            "student_id", "knowledge_point", "status", "created_at", "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    knowledge_point = Column(String(64), nullable=False)
    source_error_id = Column(Integer, ForeignKey("errors.id"), nullable=True,
                             comment="触发本次验证的错题，可空")
    variant_json = Column(Text, nullable=False,
                          comment='JSON: {prompt, knowledge_point, standard_steps, answer, mode}')
    status = Column(String(16), nullable=False, default="pending",
                    comment="pending | passed | failed")
    attempts = Column(Integer, nullable=False, default=0, comment="提交作答次数")
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    completed_at = Column(DateTime, nullable=True, comment="通过时间")


Index(
    "ix_verifications_source_error_student_created_latest",
    Verification.source_error_id,
    Verification.student_id,
    Verification.created_at.desc(),
    Verification.id.desc(),
)


class StudentAssistantPreference(Base):
    """学生明确表达的回答风格，跨会话保存；游标用于增量补录旧聊天。"""
    __tablename__ = "student_assistant_preferences"

    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    styles_json = Column(Text, nullable=False, default="[]")
    last_message_id = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentMistakeChatMessage(Base):
    """错题本专属问答；独立于主页会话，负数 mistake_id 对应自主收录题目。"""
    __tablename__ = "student_mistake_chat_messages"
    __table_args__ = (
        Index("ix_mistake_chat_student_mistake_created_id",
              "student_id", "mistake_id", "created_at", "id"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    mistake_id = Column(Integer, nullable=False)
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentMistakeCategoryReview(Base):
    """学生错题本中，某份作业的某类错因是否已学习。"""
    __tablename__ = "student_mistake_category_reviews"
    __table_args__ = (
        Index("ix_student_mistake_category_reviews_assignment_id", "assignment_id"),
    )

    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    category_key = Column(String(256), primary_key=True)
    studied_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentMistakeQuestionReview(Base):
    """学生错题本中，某份作业里的某类错因对应到单题的学习状态覆盖值。"""
    __tablename__ = "student_mistake_question_reviews"
    __table_args__ = (
        Index("ix_student_mistake_question_reviews_assignment_id", "assignment_id"),
    )

    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    question_id = Column(Integer, ForeignKey("questions.id"), primary_key=True)
    category_key = Column(String(256), primary_key=True)
    studied = Column(Boolean, nullable=False, default=True)
    studied_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentMistakeArchive(Base):
    """逐条保存错题本移出状态，不删除原始诊断记录。"""
    __tablename__ = "student_mistake_archives"
    __table_args__ = (
        Index("ix_student_mistake_archives_error_id", "error_id"),
    )

    student_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    error_id = Column(Integer, ForeignKey("errors.id"), primary_key=True)
    archived_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentMistakeEvent(Base):
    """错题本批量移出/恢复审计记录，与参考系统的 event log 对齐。"""
    __tablename__ = "student_mistake_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False, index=True)
    event_type = Column(String(48), nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class StudentQuestionCapture(Base):
    """Student-owned photo question that is answered first and only later saved on request."""
    __tablename__ = "student_question_captures"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=True, index=True)
    subject = Column(String(32), nullable=False, default="math")
    question_text = Column(Text, nullable=False)
    image_path = Column(String(256), nullable=False, index=True)
    explanation = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    saved_at = Column(DateTime, nullable=True)
    archived_at = Column(DateTime, nullable=True)


Index(
    "ix_student_question_captures_student_created_id",
    StudentQuestionCapture.student_id,
    StudentQuestionCapture.created_at.desc(),
    StudentQuestionCapture.id.desc(),
)


class SubmissionReview(Base):
    """提交审核状态（v0.9.0 新增表）。
    待审核期间，学生仍可查看诊断、错题并开始订正；审核状态控制成绩放行和通过提醒。
    整份作业结算后的百分制总分低于 60 分时，作业各题最新提交进入队列；
    服务启动时会回填符合新规则的历史作业并清理旧触发条件的待审状态。"""
    __tablename__ = "submission_reviews"
    __table_args__ = (
        Index("ix_submission_reviews_status_submission_id", "status", "submission_id"),
    )

    submission_id = Column(Integer, ForeignKey("submissions.id"), primary_key=True)
    status = Column(String(16), nullable=False, default="pending",
                    comment="pending | approved")
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True,
                         comment="审核教师，pending 时为空")
    reviewed_at = Column(DateTime, nullable=True, comment="审核时间")
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class Workbook(Base):
    """练习册知识库（v0.5.0 新增表）：教师上传的整本练习册 PDF，
    发布线下作业时可直接选用。file_path 为相对 UPLOAD_DIR 的路径
    （如 workbooks/xxx.pdf），经 /api/uploads/ 访问。"""
    __tablename__ = "workbooks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(128), nullable=False, comment="练习册名（默认取 PDF 文件名）")
    file_path = Column(String(256), nullable=False, index=True,
                        comment="相对 UPLOAD_DIR 的文件路径")
    created_at = Column(DateTime, nullable=False, default=datetime.now)


Index(
    "ix_workbooks_teacher_created_id",
    Workbook.teacher_id,
    Workbook.created_at.desc(),
    Workbook.id.desc(),
)


class AssignmentExt(Base):
    """作业扩展信息（v0.5.0 新增表）：一份作业一行，记录发布模式等附加字段。
    无 ext 行 = 线上作业（mode=online）；mode=offline 时关联练习册与页码范围。"""
    __tablename__ = "assignment_ext"

    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    mode = Column(String(16), nullable=False, default="online",
                  comment="online | offline（线下练习册作业）")
    workbook_id = Column(Integer, ForeignKey("workbooks.id"), nullable=True,
                         index=True, comment="线下作业关联的练习册，可空")
    page_range = Column(String(64), nullable=True, comment="页码/题号范围，如 第12-14页 第1-8题")
    deadline = Column(DateTime, nullable=True, comment="线下作业截止时间，可空")


# ---------------------------------------------------------------- 评分系统
# 全部走新表，不给任何现有表加列。无配置行时的口径：作业总分 = 100，
# 每题权重 = 100 / 题数（均分，动态计算，不回填）。

class AssignmentScoring(Base):
    """作业分值设置（评分系统新增表）：一份作业一行，老师发布时设定总分。
    无此行 = 总分按 100 计。"""
    __tablename__ = "assignment_scoring"

    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    total_score = Column(Float, nullable=False, default=100.0, comment="作业满分（总分）")


class QuestionWeight(Base):
    """题目分值占比（评分系统新增表）：一道题一行，weight_pct 是该题占整份
    作业总分的百分比；题目满分 = 总分 × weight_pct / 100。无此行 = 按题数均分。"""
    __tablename__ = "question_weights"

    question_id = Column(Integer, ForeignKey("questions.id"), primary_key=True)
    weight_pct = Column(Float, nullable=False, comment="分值占比 %（同作业各题合计应为 100）")


class SubmissionScore(Base):
    """提交得分（评分系统新增表）：一份提交一行。ai_score 是批改时按步骤
    对错折算的 AI 初评分；final_score 是教师审核通过时的最终分（老师可改分，
    不改则 = ai_score），审核通过前对学生的可见分一律以审核口径为准。"""
    __tablename__ = "submission_scores"

    submission_id = Column(Integer, ForeignKey("submissions.id"), primary_key=True)
    ai_score = Column(Float, nullable=False, comment="AI 初评分（按步骤得分率折算）")
    final_score = Column(Float, nullable=True, comment="最终分（审核通过时落定，老师可改）")
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True,
                        comment="最后定分/改分的教师")
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class SubmissionImage(Base):
    """学生上传作答图片与对应提交的关联；图片文件保存在 UPLOAD_DIR。"""
    __tablename__ = "submission_images"

    submission_id = Column(Integer, ForeignKey("submissions.id"), primary_key=True)
    file_path = Column(String(512), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class AssignmentGradingJob(Base):
    """One whole-assignment grading run, queued after every answer is submitted."""
    __tablename__ = "assignment_grading_jobs"
    __table_args__ = (
        Index("ix_assignment_grading_student_assignment", "student_id", "assignment_id", "id"),
        Index("ix_assignment_grading_status_created", "status", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(16), nullable=False, default="draft",
                    comment="draft | queued | processing | completed | failed | cancelled")
    progress = Column(Integer, nullable=False, default=0)
    total_questions = Column(Integer, nullable=False, default=0)
    error = Column(String(500), nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class AssignmentGradingAnswer(Base):
    """Private staged answer for an assignment grading job."""
    __tablename__ = "assignment_grading_answers"
    __table_args__ = (
        Index("uq_assignment_grading_job_question", "job_id", "question_id", unique=True),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("assignment_grading_jobs.id"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False, index=True)
    answer_text = Column(Text, nullable=True)
    image_path = Column(String(512), nullable=True, comment="相对 ASSIGNMENT_DRAFT_DIR 的私有路径")
    image_name = Column(String(255), nullable=True)
    submission_id = Column(Integer, ForeignKey("submissions.id"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)


class AssignmentGradingCheckpoint(Base):
    """保留每题成功的模型判断，重试时复用；成绩仍在整份完成后统一提交。"""
    __tablename__ = "assignment_grading_checkpoints"

    answer_id = Column(Integer, ForeignKey("assignment_grading_answers.id", ondelete="CASCADE"), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    diagnosis_json = Column(Text, nullable=False)


# ---------------------------------------------------------------- v0.13.1：提交规则 + 大题/小题

class TeacherGradingPreference(Base):
    """教师个人的 AI 批改列表低分标记阈值（百分制）。"""
    __tablename__ = "teacher_grading_preferences"

    teacher_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    low_score_threshold = Column(Integer, nullable=False, default=60)


class AssignmentSetting(Base):
    """作业提交设置（v0.13.1 新增表）：一份作业一行，无行 = 全部默认。

    allow_revision=True 表示教师在发布时勾选了「允许学生修改已提交的作答」：
    截止前学生可反复修改（每次修改生成一份新的延迟提交），AI 不立即批改，
    截止时间到后按每题最后一次提交统一批改；未勾选时每道题只能提交一次。"""
    __tablename__ = "assignment_settings"

    assignment_id = Column(Integer, ForeignKey("assignments.id"), primary_key=True)
    allow_revision = Column(Boolean, nullable=False, default=False,
                            comment="是否允许截止前修改作答（开启后延迟到截止统一批改）")


class QuestionGroup(Base):
    """大题（v0.13.1 新增表）：共享题干 + 若干小题（小题仍是普通 Question 行，
    逐题作答/批改/计分不变；分组关系见 QuestionGroupMember）。"""
    __tablename__ = "question_groups"
    __table_args__ = (
        Index(
            "ix_question_groups_assignment_order_id",
            "assignment_id",
            "order_num",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False)
    stem = Column(Text, nullable=False, comment="大题共享题干（材料/背景）")
    diagram_json = Column(Text, nullable=True, comment="可选的结构化教学图形 JSON")
    order_num = Column(Integer, nullable=False, default=0, comment="在作业题目序列中的位置（按首个小题排序）")


class DiagramJob(Base):
    """可恢复的图形生成任务；发布后关联到大题。"""
    __tablename__ = "diagram_jobs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    group_id = Column(Integer, nullable=True, index=True)
    subject = Column(String(32), nullable=False)
    question_text = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="queued", index=True)
    figure_json = Column(Text, nullable=True)
    message = Column(String(120), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class QuestionGroupMember(Base):
    """大题成员（v0.13.1 新增表）：一道小题属于一个大题。"""
    __tablename__ = "question_group_members"

    question_id = Column(Integer, ForeignKey("questions.id"), primary_key=True)
    group_id = Column(Integer, ForeignKey("question_groups.id"), nullable=False, index=True)
