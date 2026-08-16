import { useState } from 'react'
import { Alert, Button, Group, Select, Stack, Text, TextInput } from '@mantine/core'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '../api'
import { humanise } from '../format'

type Props = {
  employeeCode: string
  currencyCode: string
  currentLevel: string
  levels: string[]
  reasons: string[]
}

const today = () => new Date().toISOString().slice(0, 10)

/**
 * Record a salary change.
 *
 * The amount is a plain text field, not a number input, on purpose. A number
 * input yields a JavaScript number - a float - and JSON-encoding it can turn
 * 1650000.10 into 1650000.0999999999. Keeping the amount a string all the way
 * to the server preserves the exact decimal the user typed, which the server
 * then converts to integer minor units.
 *
 * The date field is a native input: the browser gives a real date picker,
 * localised and accessible, with no dependency.
 */
export function SalaryChangeForm({
  employeeCode,
  currencyCode,
  currentLevel,
  levels,
  reasons,
}: Props) {
  const queryClient = useQueryClient()

  const [amount, setAmount] = useState('')
  const [effectiveFrom, setEffectiveFrom] = useState(today())
  const [reason, setReason] = useState<string | null>('annual_review')
  const [newLevel, setNewLevel] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: () =>
      api.recordSalaryChange(employeeCode, {
        amount,
        currency_code: currencyCode,
        effective_from: effectiveFrom,
        reason: reason ?? 'annual_review',
        // Only sent when the user picked one, so a normal raise leaves the
        // level untouched.
        new_level: newLevel,
      }),
    onSuccess: () => {
      setAmount('')
      setNewLevel(null)
      // The employee's history and every list and analytic that includes them
      // are now stale.
      queryClient.invalidateQueries({ queryKey: ['employee', employeeCode] })
      queryClient.invalidateQueries({ queryKey: ['employees'] })
      queryClient.invalidateQueries({ queryKey: ['analytics'] })
    },
  })

  const isPromotion = reason === 'promotion'

  return (
    <Stack gap="sm">
      <Text fw={500}>Record a salary change</Text>

      <Group grow align="flex-start">
        <TextInput
          label={`New amount (${currencyCode})`}
          placeholder="1650000.00"
          value={amount}
          onChange={(event) => setAmount(event.currentTarget.value)}
          inputMode="decimal"
        />
        <TextInput
          label="Effective from"
          type="date"
          value={effectiveFrom}
          onChange={(event) => setEffectiveFrom(event.currentTarget.value)}
        />
      </Group>

      <Group grow align="flex-start">
        <Select
          label="Reason"
          data={reasons.map((value) => ({ value, label: humanise(value) }))}
          value={reason}
          onChange={setReason}
        />
        <Select
          label={isPromotion ? 'New level' : `New level (currently ${currentLevel})`}
          placeholder="Unchanged"
          clearable
          data={levels}
          value={newLevel}
          onChange={setNewLevel}
        />
      </Group>

      {isPromotion && !newLevel && (
        <Alert color="yellow" variant="light" p="xs">
          <Text size="sm">
            A promotion without a new level leaves the employee record disagreeing with the
            salary record.
          </Text>
        </Alert>
      )}

      {mutation.isError && (
        <Alert color="red" variant="light" p="xs">
          <Text size="sm">{(mutation.error as Error).message}</Text>
        </Alert>
      )}

      {mutation.isSuccess && (
        <Alert color="green" variant="light" p="xs">
          <Text size="sm">Salary change recorded.</Text>
        </Alert>
      )}

      <Group justify="flex-end">
        <Button
          onClick={() => mutation.mutate()}
          loading={mutation.isPending}
          disabled={!amount.trim()}
        >
          Record change
        </Button>
      </Group>
    </Stack>
  )
}
