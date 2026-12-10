import { useMutation } from "@tanstack/react-query";
import { Check, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Select, Textarea } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/context/ToastContext";
import { api, getErrorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { FeedbackPayload, FeedbackReason, MyFeedback } from "@/types";

interface FeedbackButtonsProps {
  workspaceId: string;
  targetId: string;
  kind: "query" | "message";
  initial?: MyFeedback | null;
  disabled?: boolean;
  className?: string;
}

const reasonLabels: Record<FeedbackReason, string> = {
  wrong_answer: "The answer is wrong",
  wrong_citation: "The citation is wrong",
  missing_information: "Important information is missing",
  other: "Something else",
};

export function FeedbackButtons({
  workspaceId,
  targetId,
  kind,
  initial,
  disabled,
  className,
}: FeedbackButtonsProps) {
  const { toast } = useToast();
  const [feedback, setFeedback] = useState<MyFeedback | null>(initial ?? null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [reason, setReason] = useState<FeedbackReason>("wrong_answer");
  const [comment, setComment] = useState("");

  useEffect(() => {
    setFeedback(initial ?? null);
  }, [initial]);

  const submit = useMutation({
    mutationFn: (payload: FeedbackPayload) =>
      kind === "query"
        ? api.queryFeedback(workspaceId, targetId, payload)
        : api.messageFeedback(workspaceId, targetId, payload),
    onSuccess: (result) => {
      setFeedback(result);
      setDialogOpen(false);
      toast({
        title: result.rating === "helpful" ? "Thanks for the feedback" : "Feedback recorded",
        description:
          result.rating === "helpful"
            ? "This helps measure answer quality."
            : "We store the reason so failures can be reviewed.",
        variant: "success",
      });
    },
    onError: (error) => {
      toast({ title: "Could not save feedback", description: getErrorMessage(error), variant: "error" });
    },
  });

  const thumbClass = (rating: "helpful" | "not_helpful") =>
    cn(
      "inline-flex h-8 w-8 items-center justify-center rounded-md border transition-colors",
      feedback?.rating === rating
        ? rating === "helpful"
          ? "border-success/40 bg-success/10 text-success"
          : "border-danger/40 bg-danger/10 text-danger"
        : "border-transparent text-muted hover:bg-surface-2 hover:text-foreground",
    );

  return (
    <div className={cn("flex items-center gap-1", className)}>
      <button
        type="button"
        aria-label="Mark this answer helpful"
        title="Helpful"
        disabled={disabled || submit.isPending}
        onClick={() => submit.mutate({ rating: "helpful", reason: "" })}
        className={thumbClass("helpful")}
      >
        {feedback?.rating === "helpful" ? (
          <Check className="h-4 w-4" />
        ) : (
          <ThumbsUp className="h-4 w-4" />
        )}
      </button>
      <button
        type="button"
        aria-label="Mark this answer not helpful"
        title="Not helpful"
        disabled={disabled || submit.isPending}
        onClick={() => {
          setReason(feedback?.reason ? feedback.reason : "wrong_answer");
          setComment(feedback?.comment ?? "");
          setDialogOpen(true);
        }}
        className={thumbClass("not_helpful")}
      >
        {feedback?.rating === "not_helpful" ? (
          <Check className="h-4 w-4" />
        ) : (
          <ThumbsDown className="h-4 w-4" />
        )}
      </button>

      <Modal
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        title="What went wrong?"
        description="This is attached to the answer and reviewed during quality evaluation."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() =>
                submit.mutate({
                  rating: "not_helpful",
                  reason,
                  comment: comment.trim(),
                })
              }
              loading={submit.isPending}
            >
              Send feedback
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Reason" htmlFor="feedback-reason">
            <Select
              id="feedback-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value as FeedbackReason)}
            >
              {(Object.keys(reasonLabels) as FeedbackReason[]).map((value) => (
                <option key={value} value={value}>
                  {reasonLabels[value]}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Details (optional)"
            htmlFor="feedback-comment"
            hint="Do not paste confidential document text."
          >
            <Textarea
              id="feedback-comment"
              rows={3}
              maxLength={2000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder="What should the answer have said or cited?"
            />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
