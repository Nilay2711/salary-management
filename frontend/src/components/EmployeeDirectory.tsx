import { useEffect, useState } from 'react'
import {
  Alert,
  Badge,
  Card,
  Center,
  Group,
  Loader,
  Pagination,
  Select,
  Table,
  Text,
  TextInput,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { formatDate, usd } from '../format'
import { EmployeeDrawer } from './EmployeeDrawer'

const PAGE_SIZE = 25

const SORT_OPTIONS = [
  { value: 'code_asc', label: 'Employee code' },
  { value: 'name_asc', label: 'Name (A–Z)' },
  { value: 'salary_desc', label: 'Salary (high to low)' },
  { value: 'salary_asc', label: 'Salary (low to high)' },
  { value: 'hire_date_desc', label: 'Most recently hired' },
  { value: 'hire_date_asc', label: 'Longest serving' },
]

/**
 * The employee directory.
 *
 * Every filter, the sort and the page are sent to the server; nothing is
 * filtered or sorted in the browser. At 10,000 employees the alternative -
 * fetching everything and filtering client-side - would ship several megabytes
 * per keystroke.
 */
export function EmployeeDirectory() {
  const [search, setSearch] = useState('')
  const [department, setDepartment] = useState<string | null>(null)
  const [level, setLevel] = useState<string | null>(null)
  const [country, setCountry] = useState<string | null>(null)
  const [status, setStatus] = useState<string | null>('true')
  const [sort, setSort] = useState('code_asc')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<string | null>(null)

  // Typing should not fire a request per character.
  const [debouncedSearch] = useDebouncedValue(search, 250)

  // Any filter change invalidates the current page number: page 7 of the old
  // result set is meaningless in the new one.
  useEffect(() => {
    setPage(1)
  }, [debouncedSearch, department, level, country, status, sort])

  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })

  const employees = useQuery({
    queryKey: ['employees', debouncedSearch, department, level, country, status, sort, page],
    queryFn: () =>
      api.employees({
        search: debouncedSearch,
        department,
        level,
        country_code: country,
        is_active: status,
        sort,
        page,
        page_size: PAGE_SIZE,
      }),
    placeholderData: (previous) => previous,
  })

  const total = employees.data?.total ?? 0
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <>
      <Card withBorder mb="md" p="md">
        <Group align="flex-end" gap="sm" wrap="wrap">
          <TextInput
            label="Search"
            placeholder="Name, code or email"
            value={search}
            onChange={(event) => setSearch(event.currentTarget.value)}
            w={240}
          />
          <Select
            label="Department"
            placeholder="All"
            clearable
            data={meta.data?.departments ?? []}
            value={department}
            onChange={setDepartment}
            w={170}
          />
          <Select
            label="Level"
            placeholder="All"
            clearable
            data={meta.data?.levels ?? []}
            value={level}
            onChange={setLevel}
            w={110}
          />
          <Select
            label="Country"
            placeholder="All"
            clearable
            data={meta.data?.countries ?? []}
            value={country}
            onChange={setCountry}
            w={120}
          />
          <Select
            label="Status"
            data={[
              { value: 'true', label: 'Active' },
              { value: 'false', label: 'Inactive' },
            ]}
            clearable
            value={status}
            onChange={setStatus}
            w={130}
          />
          <Select
            label="Sort by"
            data={SORT_OPTIONS}
            value={sort}
            onChange={(value) => setSort(value ?? 'code_asc')}
            w={200}
          />
        </Group>
      </Card>

      {employees.isError && (
        <Alert color="red" mb="md">
          {(employees.error as Error).message}
        </Alert>
      )}

      <Card withBorder p={0}>
        <Table.ScrollContainer minWidth={900}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Code</Table.Th>
                <Table.Th>Name</Table.Th>
                <Table.Th>Department</Table.Th>
                <Table.Th>Level</Table.Th>
                <Table.Th>Country</Table.Th>
                <Table.Th ta="right">Salary (local)</Table.Th>
                <Table.Th ta="right">Salary (USD)</Table.Th>
                <Table.Th>Hired</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {employees.data?.items.map((employee) => (
                <Table.Tr
                  key={employee.employee_code}
                  onClick={() => setSelected(employee.employee_code)}
                  style={{ cursor: 'pointer' }}
                >
                  <Table.Td>
                    <Text size="sm" ff="monospace">
                      {employee.employee_code}
                    </Text>
                  </Table.Td>
                  <Table.Td>
                    <Group gap={6}>
                      {employee.full_name}
                      {!employee.is_active && (
                        <Badge size="xs" color="gray" variant="light">
                          inactive
                        </Badge>
                      )}
                    </Group>
                  </Table.Td>
                  <Table.Td>{employee.department}</Table.Td>
                  <Table.Td>
                    <Badge variant="light" size="sm">
                      {employee.level}
                    </Badge>
                  </Table.Td>
                  <Table.Td>{employee.country_code}</Table.Td>
                  <Table.Td ta="right">
                    {/* Preformatted by the server, which knows the exponent. */}
                    {employee.current_salary?.formatted ?? '—'}
                  </Table.Td>
                  <Table.Td ta="right">
                    {employee.current_salary ? usd(employee.current_salary.usd_amount_minor) : '—'}
                  </Table.Td>
                  <Table.Td>{formatDate(employee.hire_date)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>

        {employees.isLoading && (
          <Center py="xl">
            <Loader size="sm" />
          </Center>
        )}

        {employees.data?.items.length === 0 && (
          <Center py="xl">
            <Text c="dimmed" size="sm">
              No employees match these filters.
            </Text>
          </Center>
        )}
      </Card>

      <Group justify="space-between" mt="md">
        <Text size="sm" c="dimmed">
          {total.toLocaleString()} {total === 1 ? 'employee' : 'employees'}
        </Text>
        <Pagination value={page} onChange={setPage} total={pageCount} size="sm" />
      </Group>

      <EmployeeDrawer
        employeeCode={selected}
        levels={meta.data?.levels ?? []}
        reasons={meta.data?.reasons ?? []}
        onClose={() => setSelected(null)}
      />
    </>
  )
}
