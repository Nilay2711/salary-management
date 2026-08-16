import {
  Badge,
  Card,
  Divider,
  Drawer,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { formatDate, humanise, usd, usdPrecise } from '../format'
import { SalaryChangeForm } from './SalaryChangeForm'

type Props = {
  employeeCode: string | null
  levels: string[]
  reasons: string[]
  onClose: () => void
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <Text size="xs" c="dimmed" tt="uppercase">
        {label}
      </Text>
      <Text size="sm">{value}</Text>
    </div>
  )
}

/**
 * Employee detail: current compensation, full history, and the raise form.
 *
 * History is shown in full and newest first. It is the answer to "when was
 * their last raise" and "what did we pay them last year", which a mutable
 * salary column could never provide.
 */
export function EmployeeDrawer({ employeeCode, levels, reasons, onClose }: Props) {
  const employee = useQuery({
    queryKey: ['employee', employeeCode],
    queryFn: () => api.employee(employeeCode!),
    enabled: Boolean(employeeCode),
  })

  const detail = employee.data

  return (
    <Drawer
      opened={Boolean(employeeCode)}
      onClose={onClose}
      position="right"
      size="lg"
      title={detail ? detail.full_name : 'Employee'}
    >
      {employee.isLoading && <Loader size="sm" />}

      {detail && (
        <Stack gap="lg">
          <SimpleGrid cols={2} spacing="sm">
            <Field label="Employee code" value={detail.employee_code} />
            <Field label="Email" value={detail.email} />
            <Field label="Department" value={detail.department} />
            <Field label="Level" value={detail.level} />
            <Field label="Country" value={detail.country_code} />
            <Field label="Hired" value={formatDate(detail.hire_date)} />
          </SimpleGrid>

          <Card withBorder padding="md">
            <Text size="xs" c="dimmed" tt="uppercase">
              Current salary
            </Text>
            {detail.current_salary ? (
              <Group align="baseline" gap="xs" mt={4}>
                <Title order={3}>{detail.current_salary.formatted}</Title>
                <Text c="dimmed" size="sm">
                  {usdPrecise(detail.current_salary.usd_amount_minor)}
                </Text>
              </Group>
            ) : (
              <Text mt={4} c="dimmed">
                No salary recorded yet
              </Text>
            )}
          </Card>

          <div>
            <Text fw={500} mb="xs">
              Salary history
            </Text>
            <Table striped withTableBorder>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Effective</Table.Th>
                  <Table.Th>Reason</Table.Th>
                  <Table.Th ta="right">Amount</Table.Th>
                  <Table.Th ta="right">USD</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {detail.salary_history.map((salary) => (
                  <Table.Tr key={`${salary.effective_from}-${salary.amount_minor}`}>
                    <Table.Td>{formatDate(salary.effective_from)}</Table.Td>
                    <Table.Td>
                      <Badge
                        size="sm"
                        variant="light"
                        color={salary.reason === 'promotion' ? 'grape' : 'blue'}
                      >
                        {humanise(salary.reason)}
                      </Badge>
                    </Table.Td>
                    <Table.Td ta="right">{salary.formatted}</Table.Td>
                    <Table.Td ta="right">{usd(salary.usd_amount_minor)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            {detail.salary_history.length === 0 && (
              <Text c="dimmed" size="sm" mt="xs">
                No records yet.
              </Text>
            )}
          </div>

          <Divider />

          <SalaryChangeForm
            employeeCode={detail.employee_code}
            currencyCode={detail.currency_code}
            currentLevel={detail.level}
            levels={levels}
            reasons={reasons}
          />
        </Stack>
      )}
    </Drawer>
  )
}
